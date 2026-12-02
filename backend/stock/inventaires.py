"""Inventaire d'un site : ouvrir, compter et recompter une ligne, valider, clore (ADR 0025, M-24).

Ouvrir et compter : qui a `stock.saisir_inventaire` et le site dans son périmètre en écriture
(ADR 0002) ; valider et clore : qui a `stock.valider_inventaire` (T840), son propre comptage
compris. Un magasin qui ne vend pas son propre stock n'a pas d'inventaire (ADR 0023).

Compter n'écrit aucun stock : la ligne garde la quantité comptée (zéro ou plus), le stock lu
par le serveur (le solde, lu `FOR SHARE`) et l'instant de ce relevé (`saisi_le`, horloge de la
base, celle des dates de saisie), et l'heure du comptage (`compte_le`, le relevé par défaut ;
donnée, jamais future et antidatée selon H35, T841). Recompter remplace tout cela.

Une ligne est « à recompter » (`metier.inventaires.a_recompter`) dès qu'un mouvement de
l'article sur le site est daté après l'heure du comptage ou saisi après le relevé, ou que le
solde n'est plus le stock lu (T870).

Valider écrit, sous les verrous du service unique (ADR 0004), une seule opération de nature
`inventaire` datée de la validation, référence le numéro de l'inventaire : un mouvement par
ligne valide d'écart non nul (compté − lu). Une ligne sans écart est validée sans mouvement ;
les lignes à recompter sont rendues en refus par ligne, les autres passent (ADR 0025, B1).
Toutes à recompter : refus, rien n'est écrit. Un article non compté n'est jamais touché (C2).

Verrous, dans l'ordre : l'inventaire (`FOR UPDATE`), puis le site, les articles et les soldes
des lignes en attente (`verrouiller_ensemble`, T70), repris tels quels par le service.

Clés (ADR 0007) : l'ouverture porte la sienne (`Inventaire.cle`) ; celle de la validation est
posée sur chaque ligne validée (`cle_validation`) et devient celle de l'opération s'il y a un
écart (T872) : la même clé, du même validateur, sur le même inventaire, rend la validation
déjà faite sans rien écrire ; d'un autre, d'un autre inventaire ou d'un autre geste, 409.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import Max
from django.utils import timezone

from comptes.perimetre import SiteNonAutorise, exiger_site, sites_en_lecture
from metier.dates import controler_date_reelle
from metier.erreurs import RefusMetier
from metier.inventaires import (
    CLOS,
    a_recompter,
    controler_non_validee,
    controler_ouvert,
    ecart,
)
from metier.quantites import lire_quantite_ou_zero
from metier.referentiels import controler_stock_propre, controler_utilisable
from referentiels.models import Article, Site

from .gestes import _refus, exiger_droit
from .models import Inventaire, LigneInventaire, Mouvement, Nature, Operation, Solde
from .services import CleDejaUtilisee, Ligne, enregistrer_operation, verrouiller_ensemble

DROIT_SAISIR = "stock.saisir_inventaire"
DROIT_VALIDER = "stock.valider_inventaire"
INVENTAIRE_INCONNU = "Inventaire inconnu."
CONTRAINTE_CLE = "stock_inventaire_cle_unique"
A_RECOMPTER = "l'article a bougé sur le site depuis son comptage : recomptez la ligne."


@dataclass(frozen=True)
class Resultat:
    """L'inventaire relu en base, et si l'ouverture était déjà faite sous cette clé."""

    inventaire: Inventaire
    deja_enregistre: bool


@dataclass(frozen=True)
class Validation:
    """Ce que rend une validation : les lignes validées sous sa clé, l'opération écrite (ou
    `None` sans écart), les lignes à recompter refusées une à une (forme des refus du
    service, T74) et si la clé avait déjà servi."""

    inventaire: Inventaire
    operation: Operation | None
    validees: list[int]
    refusees: list[dict]
    deja_enregistree: bool


@dataclass(frozen=True)
class EtatArticle:
    """Ce que la base dit d'un article sur un site, pour juger « à recompter »."""

    solde: Decimal
    dernier_mouvement_date: datetime | None
    derniere_saisie: datetime | None


def ouvrir_inventaire(utilisateur, *, site: Site | int, cle: UUID) -> Resultat:
    """Ouvre un inventaire sur le site, ou lève `RefusMetier`, `SiteNonAutorise`,
    `CleDejaUtilisee`."""
    _exiger_cle_et_session(utilisateur, cle)
    deja = _ouverture_deja_faite(utilisateur, cle)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT_SAISIR, "d'ouvrir un inventaire")
    site_lu = exiger_site(utilisateur, site)
    _controler_stock_propre(site_lu)
    try:
        with transaction.atomic():
            inventaire = Inventaire.objects.create(site=site_lu, auteur=utilisateur, cle=cle)
    except IntegrityError as erreur:
        # Même clé envoyée deux fois en même temps : l'index unique a fait attendre la seconde.
        if _contrainte(erreur) != CONTRAINTE_CLE:
            raise
        deja = _ouverture_deja_faite(utilisateur, cle)
        if deja is None:
            raise
        return deja
    return Resultat(Inventaire.objects.get(pk=inventaire.pk), deja_enregistre=False)


def compter_ligne(
    utilisateur,
    inventaire: Inventaire | int,
    *,
    article: object,
    quantite: object,
    compte_le: datetime | None = None,
    maintenant: datetime | None = None,
) -> LigneInventaire:
    """Compte un article de l'inventaire, ou le recompte tant que sa ligne n'est pas validée.
    N'écrit aucun mouvement ; lève `RefusMetier` ou `SiteNonAutorise`."""
    exiger_droit(utilisateur, DROIT_SAISIR, "de compter un inventaire")
    try:
        quantite = lire_quantite_ou_zero(quantite)
    except RefusMetier as refus:
        raise RefusMetier(refus.message, champs={"quantite": refus.message}) from None
    if compte_le is not None:
        _controler_heure(utilisateur, compte_le, maintenant or timezone.now())

    with transaction.atomic():
        lu = _verrouiller(utilisateur, inventaire)
        site = exiger_site(utilisateur, lu.site_id)
        controler_ouvert(lu.etat, lu.numero)
        _controler_stock_propre(site)
        article_lu = _article(article)
        ligne = (
            LigneInventaire.objects.select_for_update()
            .filter(inventaire=lu, article=article_lu)
            .first()
        )
        if ligne is not None:
            controler_non_validee(ligne.validee, str(article_lu))
        stock_lu, saisi_le = _relever(site.pk, article_lu.pk)
        valeurs = {
            "quantite_comptee": quantite,
            "stock_lu": stock_lu,
            "saisi_le": saisi_le,
            "compte_le": compte_le or saisi_le,
            "auteur": utilisateur,
        }
        if ligne is None:
            ligne = LigneInventaire.objects.create(inventaire=lu, article=article_lu, **valeurs)
        else:
            for champ, valeur in valeurs.items():
                setattr(ligne, champ, valeur)
            ligne.save(update_fields=list(valeurs))
    return LigneInventaire.objects.get(pk=ligne.pk)


def valider_inventaire(
    utilisateur,
    inventaire: Inventaire | int,
    *,
    cle: UUID,
    maintenant: datetime | None = None,
) -> Validation:
    """Valide les lignes comptées en attente : écrit leurs écarts dans une opération
    `inventaire`, refuse une à une celles à recompter ; ou lève `RefusMetier`
    (`details["lignes"]` si aucune ne passe), `SiteNonAutorise`, `CleDejaUtilisee`."""
    _exiger_cle_et_session(utilisateur, cle)
    deja = _validation_deja_faite(utilisateur, cle, inventaire)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT_VALIDER, "de valider un inventaire")
    maintenant = maintenant or timezone.now()

    with transaction.atomic():
        lu = _verrouiller(utilisateur, inventaire)
        # Une même clé envoyée deux fois en même temps attendait ce verrou (ADR 0007).
        deja = _validation_deja_faite(utilisateur, cle, inventaire)
        if deja is not None:
            return deja
        site = exiger_site(utilisateur, lu.site_id)
        controler_ouvert(lu.etat, lu.numero)
        _controler_stock_propre(site)
        rangs = {
            pk: rang
            for rang, pk in enumerate(lu.lignes.order_by("id").values_list("pk", flat=True), 1)
        }
        attente = list(
            lu.lignes.filter(valide_le__isnull=True).select_related("article").order_by("id")
        )
        if not attente:
            raise RefusMetier(f"Aucune ligne de l'inventaire {lu.numero} n'attend sa validation.")
        articles = {ligne.article_id for ligne in attente}
        verrouiller_ensemble({site.pk}, articles, {(site.pk, a) for a in articles})
        etats = etats_des_articles(site.pk, articles)

        refusees, valides = [], []
        for ligne in attente:
            message = _pourquoi_recompter(ligne, etats[ligne.article_id], maintenant)
            if message is None:
                valides.append(ligne)
            else:
                refus = _refus(rangs[ligne.pk], ligne.article, site.pk, message)
                refusees.append(refus)
        if not valides:
            message = refusees[0]["message"] if len(refusees) == 1 else None
            raise RefusMetier(
                message or f"{len(refusees)} lignes à recompter : rien n'est validé.",
                lignes=refusees,
            )

        operation = _ecrire_les_ecarts(utilisateur, lu, site, valides, rangs, cle, maintenant)
        moment = timezone.now()
        avec_ecart = [ligne.pk for ligne in valides if ligne.quantite_comptee != ligne.stock_lu]
        sans_ecart = [ligne.pk for ligne in valides if ligne.quantite_comptee == ligne.stock_lu]
        validation = {"valide_par": utilisateur, "valide_le": moment, "cle_validation": cle}
        LigneInventaire.objects.filter(pk__in=avec_ecart).update(**validation, operation=operation)
        LigneInventaire.objects.filter(pk__in=sans_ecart).update(**validation)
    return Validation(
        Inventaire.objects.get(pk=lu.pk),
        operation,
        [ligne.pk for ligne in valides],
        refusees,
        deja_enregistree=False,
    )


def clore_inventaire(utilisateur, inventaire: Inventaire | int) -> Inventaire:
    """Clôt l'inventaire : il ne change plus, ses lignes non validées sont gardées (T841)."""
    exiger_droit(utilisateur, DROIT_VALIDER, "de clore un inventaire")
    with transaction.atomic():
        lu = _verrouiller(utilisateur, inventaire)
        exiger_site(utilisateur, lu.site_id)
        controler_ouvert(lu.etat, lu.numero)
        lu.etat = CLOS
        lu.clos_par = utilisateur
        lu.clos_le = timezone.now()
        lu.save(update_fields=["etat", "clos_par", "clos_le"])
    return Inventaire.objects.get(pk=lu.pk)


def inventaires_lisibles(utilisateur):
    """Les inventaires des sites que l'utilisateur lit (ADR 0009)."""
    return Inventaire.objects.filter(site__in=sites_en_lecture(utilisateur).values("pk"))


def etats_des_articles(site: int, articles: set[int]) -> dict[int, EtatArticle]:
    """Solde, dernier mouvement daté et dernière saisie de chaque article sur le site, hors
    transit (ce qu'il faut pour juger « à recompter »)."""
    soldes = dict(
        Solde.objects.filter(site_id=site, article_id__in=articles).values_list(
            "article_id", "quantite"
        )
    )
    derniers = {
        ligne["article_id"]: ligne
        for ligne in Mouvement.objects.filter(
            site_id=site, article_id__in=articles, en_transit=False
        )
        .values("article_id")
        .annotate(date=Max("date_reelle"), saisie=Max("operation__date_saisie"))
    }
    return {
        article: EtatArticle(
            soldes.get(article, Decimal(0)),
            derniers.get(article, {}).get("date"),
            derniers.get(article, {}).get("saisie"),
        )
        for article in articles
    }


def ligne_a_recompter(ligne: LigneInventaire, etat: EtatArticle) -> bool:
    return a_recompter(
        compte_le=ligne.compte_le,
        saisi_le=ligne.saisi_le,
        stock_lu=ligne.stock_lu,
        solde=etat.solde,
        dernier_mouvement_date=etat.dernier_mouvement_date,
        derniere_saisie=etat.derniere_saisie,
    )


def _pourquoi_recompter(
    ligne: LigneInventaire, etat: EtatArticle, maintenant: datetime
) -> str | None:
    if ligne_a_recompter(ligne, etat):
        return f"{ligne.article} : {A_RECOMPTER}"
    if ligne.compte_le > maintenant:  # date de validation donnée plus tôt (volume, essais)
        return f"{ligne.article} : comptée après la date de la validation."
    return None


def _ecrire_les_ecarts(utilisateur, inventaire, site, valides, rangs, cle, maintenant):
    """Une opération `inventaire` pour les écarts non nuls, par le service unique ; `None`
    sans écart. Un refus du service garde le rang des lignes de l'inventaire."""
    lignes = [
        Ligne(article=ligne.article_id, quantite=ecart(ligne.quantite_comptee, ligne.stock_lu))
        for ligne in valides
        if ligne.quantite_comptee != ligne.stock_lu
    ]
    if not lignes:
        return None
    try:
        enregistrement = enregistrer_operation(
            utilisateur,
            nature=Nature.INVENTAIRE,
            site=site,
            date_reelle=maintenant,
            cle=cle,
            lignes=lignes,
            reference=inventaire.numero,
            maintenant=maintenant,
        )
    except RefusMetier as refus:
        par_article = {ligne.article_id: rangs[ligne.pk] for ligne in valides}
        for refusee in refus.details.get("lignes") or []:
            refusee["rang"] = par_article.get(refusee.get("article_id"), refusee["rang"])
        raise
    if enregistrement.deja_enregistree:
        # La clé a servi, en même temps, à la validation d'un autre inventaire.
        raise CleDejaUtilisee()
    return enregistrement.operation


def _relever(site: int, article: int) -> tuple[Decimal, datetime]:
    """Le solde présent (`FOR SHARE` : un geste en cours sur ce solde finit d'abord) et
    l'instant du relevé, à l'horloge de la base, celle des dates de saisie (H21)."""
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT quantite FROM stock_solde WHERE site_id = %s AND article_id = %s FOR SHARE",
            [site, article],
        )
        trouve = curseur.fetchone()
        curseur.execute("SELECT clock_timestamp()")
        (moment,) = curseur.fetchone()
    return (trouve[0] if trouve else Decimal("0.000")), moment


def _controler_heure(utilisateur, compte_le: object, maintenant: datetime) -> None:
    """Jamais future ; antidatée selon les droits `antidater` (H35, T841)."""
    if not isinstance(compte_le, datetime):
        message = "L'heure du comptage est une date et une heure."
        raise RefusMetier(message, champs={"compte_le": message})
    try:
        controler_date_reelle(
            compte_le,
            maintenant,
            antidater=utilisateur.has_perm("stock.antidater"),
            antidater_long=utilisateur.has_perm("stock.antidater_long"),
        )
    except RefusMetier as refus:
        message = refus.message.replace("La date réelle", "L'heure du comptage")
        raise RefusMetier(message, champs={"compte_le": message}) from None


def _controler_stock_propre(site: Site) -> None:
    try:  # un magasin qui ne vend pas son propre stock n'a pas d'inventaire (ADR 0023)
        controler_stock_propre(str(site), site.nature, site.vend_son_stock)
    except RefusMetier as refus:
        raise RefusMetier(refus.message, champs={"site": refus.message}) from None


def _article(article: object) -> Article:
    trouve = None
    if isinstance(article, int) and not isinstance(article, bool):
        trouve = Article.objects.filter(pk=article).first()
    elif isinstance(article, Article):
        trouve = article
    if trouve is None:
        raise RefusMetier("Article inconnu.", champs={"article": "Article inconnu."})
    try:
        controler_utilisable(trouve.archive, str(trouve))
    except RefusMetier as refus:
        raise RefusMetier(refus.message, champs={"article": refus.message}) from None
    return trouve


def _verrouiller(utilisateur, inventaire: Inventaire | int) -> Inventaire:
    """L'inventaire verrouillé (`FOR UPDATE`), s'il est lu par l'utilisateur ; sinon le même
    refus que pour un inventaire inconnu (ADR 0009, T183)."""
    inventaire_id = getattr(inventaire, "pk", inventaire)
    if not isinstance(inventaire_id, int) or isinstance(inventaire_id, bool):
        raise RefusMetier(INVENTAIRE_INCONNU)
    lu = Inventaire.objects.select_for_update().filter(pk=inventaire_id).first()
    if lu is None or not sites_en_lecture(utilisateur).filter(pk=lu.site_id).exists():
        raise RefusMetier(INVENTAIRE_INCONNU)
    return lu


def _exiger_cle_et_session(utilisateur, cle: object) -> None:
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        raise SiteNonAutorise()


def _ouverture_deja_faite(utilisateur, cle: UUID) -> Resultat | None:
    inventaire = Inventaire.objects.filter(cle=cle).first()
    if inventaire is None:
        return None
    if inventaire.auteur_id != utilisateur.pk:
        raise CleDejaUtilisee()
    return Resultat(inventaire, deja_enregistre=True)


def _validation_deja_faite(utilisateur, cle: UUID, demande: Inventaire | int) -> Validation | None:
    """La validation faite sous cette clé, ou `None` ; `CleDejaUtilisee` si la clé est celle
    d'un autre validateur, d'un autre inventaire que celui demandé, ou d'un autre geste."""
    lignes = list(LigneInventaire.objects.filter(cle_validation=cle).order_by("id"))
    operation = Operation.objects.filter(cle=cle).first()
    if not lignes:
        if operation is not None:  # la clé d'une autre opération
            raise CleDejaUtilisee()
        return None
    if (
        {ligne.inventaire_id for ligne in lignes} != {getattr(demande, "pk", demande)}
        or {ligne.valide_par_id for ligne in lignes} != {utilisateur.pk}
        or (operation is not None and operation.nature != Nature.INVENTAIRE)
    ):
        raise CleDejaUtilisee()
    return Validation(
        Inventaire.objects.get(pk=lignes[0].inventaire_id),
        operation,
        [ligne.pk for ligne in lignes],
        [],
        deja_enregistree=True,
    )


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)
