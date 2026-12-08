"""Le service unique qui enregistre une opération et ses mouvements (ADR 0004, M-3).

Tout geste qui écrit du stock passe par `enregistrer_operation`, dans cet ordre :
1. clé d'idempotence déjà connue : même auteur et même nature, l'opération est
   rendue sans rien écrire ; sinon `CleDejaUtilisee` (ADR 0007, T72) ;
2. saisie : site de l'opération dans le périmètre en écriture (`exiger_site`,
   ADR 0002), date réelle (`metier.dates`, droits `antidater` et
   `antidater_long`), motif des natures qui l'exigent, quantités ; une ligne en
   transit hors envoi, réception et leur contre-passation est refusée (T73, M-10, M-20) ;
3. dans une transaction (celle du geste, après son verrou de la commande ou du
   transfert, T98) : verrou partagé des sites touchés, puis des articles,
   triés par id (`FOR SHARE`, T70) ; ordre des dates par rapport au stock
   initial du site de l'opération (B7) ; lignes
   refusées : article ou site archivé, ligne hors transit sur un autre site
   que celui de l'opération (ADR 0002, 0003, T73), ligne (en transit comprise) sur un
   magasin qui ne vend pas son propre stock, quelle que soit la nature (ADR 0023, T804) ;
4. soldes manquants créés à zéro, puis verrouillés (`FOR UPDATE`), triés par
   site puis article (ADR 0004) ; Python n'écrit jamais leur quantité ; puis
   nouvelle lecture de la clé ;
5. le stock que chaque ligne hors transit laissera est constaté, négatif ou non : aucune
   écriture n'est refusée faute de stock, ni à une date passée (ADR 0027, M-25) ; seul
   un solde hors des bornes de sa colonne est refusé (`stock_apres_mouvement`, T1040) ;
   tous les refus de ligne réunis en un seul `RefusMetier` (T74) ;
6. insertion de l'opération (la base pose `date_saisie`, sauf d'un
   superutilisateur, H58), puis des mouvements,
   qui recopient sa date réelle (ADR 0003) ; le déclencheur tient le solde ;
7. le constat est rendu avec l'opération (`Enregistrement.stocks`) : par ligne hors
   transit, le stock présent écrit après le geste (T1042) ; vide au rejeu d'une clé (T1043).

Règles pour les gestes (M-4 et après) :
- ordre global des verrous : la commande (ADR 0008) ou le transfert (réception,
  T98), puis les sites, les articles et les soldes, chacun trié ; un geste qui
  verrouille d'abord autre chose ouvre sa transaction, prend son verrou, puis
  appelle ce service ;
- un geste lit la clé (`operation_deja_enregistree`) avant ses propres
  contrôles, et n'écrit pas ses lignes de détail si l'opération est déjà
  enregistrée (`Enregistrement.deja_enregistree`) ;
- un seul appel à ce service par transaction, sauf deux appels après `verrouiller_ensemble`
  (annuler et remplacer, ADR 0020) ou un appel par site après verrouillage (M-15, T341) ;
- le geste juge ses droits et s'il exige des lignes ; il lit les quantités
  saisies avec `metier.quantites.lire_quantite`.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from comptes.perimetre import (
    SiteArchive,
    SiteNonAutorise,
    exiger_site,
    exiger_site_de_livraison,
)
from metier.dates import controler_date_reelle, controler_date_saisie, controler_ordre
from metier.disponibilite import stock_apres_mouvement
from metier.erreurs import RefusMetier
from metier.quantites import exiger_signee
from metier.referentiels import controler_stock_propre, controler_utilisable
from referentiels.models import Article, Site

from .models import AVEC_MOTIF, Mouvement, Nature, Operation

CONTRAINTE_CLE = "stock_operation_cle_unique"
AVEC_TRANSIT = (Nature.ENVOI, Nature.RECEPTION)  # natures qui écrivent du transit (T73, M-10)
PAR_SITE_DE_LIVRAISON = (Nature.LIVRAISON, Nature.RETOUR)  # ADR 0015, 0016
CONTRAINTE_STOCK_INITIAL = "stock_operation_un_stock_initial_par_site"
CONTRAINTE_EMPREINTE = "stock_operation_empreinte_unique"  # index de `stock/0005` (H61, T165)


@dataclass(frozen=True)
class Ligne:
    """Un mouvement demandé : article, quantité signée, site (celui de l'opération par défaut).

    Seule une ligne en transit peut porter un autre site que celui de l'opération.
    """

    article: int
    quantite: Decimal
    site: int | None = None
    en_transit: bool = False


@dataclass(frozen=True)
class StockApres:
    """Le constat d'une ligne hors transit (ADR 0027) : le stock présent du (site, article)
    écrit après cet appel du service, négatif ou non ; `rang` : celui de la ligne dans les
    lignes reçues par l'appel, à partir de 1, lignes en transit comptées.

    Un geste qui appelle le service plusieurs fois dans sa transaction (remplacement,
    déplacement, livraison depuis plusieurs sites) reçoit un constat par appel : celui d'un
    appel suivi d'un autre sur le même (site, article) est un état intermédiaire, et le rang
    est celui de l'appel, pas celui de la saisie. Le geste qui voudra le montrer (A-30) prend
    le dernier constat de chaque (site, article) et le recale, comme il recale ses refus."""

    rang: int
    site: int
    article: int
    quantite: Decimal


@dataclass(frozen=True)
class Enregistrement:
    """Ce que rend le service : l'opération relue en base, si elle existait déjà, et le
    constat de ses lignes hors transit, dans l'ordre reçu (`stocks`, ADR 0027). Au rejeu
    d'une clé, rien n'est écrit : le constat est vide (T1043)."""

    operation: Operation
    deja_enregistree: bool
    stocks: tuple[StockApres, ...] = ()


class CleDejaUtilisee(Exception):
    """La clé désigne le geste d'un autre utilisateur, ou d'une autre nature ; l'API la
    rend en 409 (ADR 0007). Le message ne dit rien de ce geste."""

    message = "Cette clé désigne déjà un autre geste : rien n'a été enregistré."

    def __init__(self):
        super().__init__(self.message)


def operation_deja_enregistree(utilisateur, cle: UUID, nature: str) -> Enregistrement | None:
    """L'opération de cette clé si elle existe, ou `None` ; `CleDejaUtilisee` si elle est
    d'un autre auteur ou d'une autre nature (ADR 0007)."""
    operation = Operation.objects.filter(cle=cle).first()
    if operation is None:
        return None
    if operation.auteur_id != utilisateur.pk or operation.nature != nature:
        raise CleDejaUtilisee()
    return Enregistrement(operation, deja_enregistree=True)


def enregistrer_operation(
    utilisateur,
    *,
    nature: str,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[Ligne] = (),
    motif: str = "",
    reference: str = "",
    maintenant: datetime | None = None,
    date_saisie: datetime | None = None,
    magasin_de_la_commande: Site | int | None = None,
    remplace: int | None = None,
    annule: int | None = None,
    date_libre: bool = False,
) -> Enregistrement:
    """Enregistre l'opération et ses mouvements, ou lève l'erreur qui dit pourquoi.

    `date_saisie` : réservée à un superutilisateur actif (reprise de données,
    réparation), bornée par `controler_date_saisie` ; aucune route ni aucun écran ne
    la passe (H58, T164). Sans elle, la base pose l'heure de l'insertion, et elle
    remplace celle d'un autre auteur même en SQL brut (`stock/0005`).

    `magasin_de_la_commande` : livraison et retour seulement (ADR 0015, 0016) ; le site se
    juge alors par `exiger_site_de_livraison` (le magasin ou l'un de ses dépôts) au lieu
    d'`exiger_site`. Pour toute autre nature, `RuntimeError` : erreur de programme.

    `remplace`, `annule`, `date_libre` : « annuler et remplacer » (ADR 0020, M-18), réservés au
    superutilisateur actif : `annule` (id de l'original) est celui d'une contre-passation,
    `remplace` celui d'un document corrigé ; `date_libre` supprime le plafond d'antidatage (le
    futur reste refusé). Un seul des deux liens à la fois ; `annule` si et seulement si la
    nature est `contre_passation`, sinon `RuntimeError` : erreur de programme.

    Erreurs : `SiteNonAutorise` (403), `CleDejaUtilisee` (409), `RefusMetier`
    (saisie refusée ; `details["lignes"]` liste les lignes refusées). Un stock qui ne
    suffit pas n'est pas une erreur : le stock écrit après le geste est rendu, négatif ou
    non, dans `stocks` (ADR 0027).
    """
    if magasin_de_la_commande is not None and nature not in PAR_SITE_DE_LIVRAISON:
        raise RuntimeError("Seules la livraison et le retour se jugent par le magasin.")
    if remplace is not None and annule is not None:
        raise RuntimeError("Un document remplace ou annule un original, pas les deux.")
    if (annule is not None) != (nature == Nature.CONTRE_PASSATION):
        raise RuntimeError("Seule une contre-passation annule un original, et elle l'annule.")
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")
    if nature not in Nature.values:
        raise RefusMetier("Nature d'opération inconnue.", nature=nature)
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        raise SiteNonAutorise()
    if (remplace or annule or date_libre) and not utilisateur.is_superuser:  # inactif : refusé
        raise RefusMetier("Seul le superutilisateur annule et remplace un document (ADR 0020).")

    deja = operation_deja_enregistree(utilisateur, cle, nature)
    if deja is not None:
        return deja

    if magasin_de_la_commande is None:
        # La réception vérifie déjà ce contexte dans ecrire_reception. La réception
        # attachée à un déplacement se fait sur la destination de l'envoi.
        site_operation = exiger_site(
            utilisateur, site, appliquer_magasin_courant=nature != Nature.RECEPTION
        )
    else:
        site_operation = exiger_site_de_livraison(utilisateur, magasin_de_la_commande, site)
    maintenant = maintenant or timezone.now()
    controler_date_reelle(
        date_reelle,
        maintenant,
        superutilisateur=utilisateur.is_superuser,
        libre=date_libre,
    )
    if date_saisie is not None:
        if not utilisateur.is_superuser:  # inactif : refusé plus haut
            raise RefusMetier("Seul un superutilisateur donne la date de saisie (H58).")
        controler_date_saisie(date_saisie, date_reelle, maintenant)
    if nature in AVEC_MOTIF and not motif.strip():
        raise RefusMetier("Une correction, une annulation ou un retour porte un motif.")
    if "\x00" in motif or "\x00" in reference:  # PostgreSQL refuse l'octet nul (DataError)
        raise RefusMetier("Un motif ou une référence ne contient pas de caractère nul.")
    if not _encodable(motif) or not _encodable(reference):  # psycopg : UnicodeEncodeError
        raise RefusMetier("Un motif ou une référence ne contient que des caractères valides.")
    lignes = [_ligne_complete(ligne, site_operation.pk) for ligne in lignes]
    if any(ligne.en_transit for ligne in lignes) and not _ecrit_du_transit(nature, annule):
        # Sinon le site de la ligne en transit lirait l'opération, son auteur et son motif.
        raise RefusMetier(
            "Seuls l'envoi et la réception d'un transfert, et la contre-passation de l'un "
            "d'eux, écrivent du transit (T73, M-20)."
        )
    _controler_doublons(lignes)

    try:
        with transaction.atomic():
            return _enregistrer(
                utilisateur,
                nature,
                site_operation.pk,
                date_reelle,
                cle,
                lignes,
                motif,
                reference,
                date_saisie,
                remplace,
                annule,
            )
    except _DejaEnregistree as deja:  # sortie de la transaction : rien n'est gardé
        return deja.enregistrement


def _ecrit_du_transit(nature: str, annule: int | None) -> bool:
    """Envoi et réception ; et la contre-passation de l'un d'eux, qui défait leur transit (M-20)."""
    if nature in AVEC_TRANSIT:
        return True
    if nature != Nature.CONTRE_PASSATION:
        return False
    original = Operation.objects.filter(pk=annule).values_list("nature", flat=True).first()
    return original in AVEC_TRANSIT


def _encodable(texte: str) -> bool:
    """Faux pour un texte que PostgreSQL ne peut pas recevoir (demi-paire UTF-16 isolée)."""
    try:
        texte.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


class _DejaEnregistree(Exception):
    """Lève hors de la transaction le geste trouvé en cours de route : les soldes créés
    à zéro pour lui sont défaits avec elle."""

    def __init__(self, enregistrement: Enregistrement):
        super().__init__()
        self.enregistrement = enregistrement


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def _ligne_complete(ligne: Ligne, site_operation: int) -> Ligne:
    return Ligne(
        article=ligne.article,
        quantite=exiger_signee(ligne.quantite, "quantité d'un mouvement"),
        site=ligne.site if ligne.site is not None else site_operation,
        en_transit=ligne.en_transit,
    )


def _controler_doublons(lignes: list[Ligne]) -> None:
    vus = set()
    for ligne in lignes:
        cle = (ligne.site, ligne.article, ligne.en_transit)
        if cle in vus:
            raise RefusMetier(
                "Un article ne figure qu'une fois par opération, site et état (B8).",
                article_id=ligne.article,
            )
        vus.add(cle)


def _enregistrer(
    utilisateur,
    nature: str,
    site_operation: int,
    date_reelle: datetime,
    cle: UUID,
    lignes: list[Ligne],
    motif: str,
    reference: str,
    date_saisie: datetime | None,
    remplace: int | None,
    annule: int | None,
) -> Enregistrement:
    sites = _verrouiller(Site, {site_operation} | {ligne.site for ligne in lignes}, "Site inconnu.")
    if sites[site_operation].archive:  # archivé entre le contrôle et le verrou (T130)
        raise SiteArchive()

    articles = _verrouiller(Article, {ligne.article for ligne in lignes}, "Article inconnu.")
    _controler_stock_initial(nature, site_operation, date_reelle)

    refus: list[dict] = []
    utilisables: list[tuple[int, Ligne]] = []
    for rang, ligne in enumerate(lignes, start=1):
        site = sites[ligne.site]
        try:
            if not ligne.en_transit and ligne.site != site_operation:
                raise RefusMetier(
                    "Hors transit, un mouvement est sur le site de l'opération, "
                    f"pas sur « {site} »."
                )
            controler_utilisable(articles[ligne.article].archive, str(articles[ligne.article]))
            controler_utilisable(site.archive, str(site))
            # Relu après le verrou du site : un passage à « non » simultané attend le geste.
            controler_stock_propre(str(site), site.nature, site.vend_son_stock)
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, ligne, articles[ligne.article], erreur, False))
        else:
            utilisables.append((rang, ligne))

    hors_transit = [(rang, ligne) for rang, ligne in utilisables if not ligne.en_transit]
    soldes = _verrouiller_soldes({(ligne.site, ligne.article) for _, ligne in hors_transit})
    # Le second de deux envois simultanés de la même clé attendait le verrou d'un solde ;
    # sans solde commun, c'est l'index unique qui le fera attendre (plus bas).
    deja = operation_deja_enregistree(utilisateur, cle, nature)
    if deja is not None:
        raise _DejaEnregistree(deja)
    stocks: list[StockApres] = []
    for rang, ligne in hors_transit:
        solde = soldes[(ligne.site, ligne.article)]
        try:
            apres = stock_apres_mouvement(solde, ligne.quantite)
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, ligne, articles[ligne.article], erreur, True))
        else:
            stocks.append(StockApres(rang, ligne.site, ligne.article, apres))

    if refus:
        refus.sort(key=lambda ligne: ligne["rang"])
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)

    try:
        with transaction.atomic():
            operation = Operation.objects.create(
                nature=nature,
                site_id=site_operation,
                auteur=utilisateur,
                date_reelle=date_reelle,
                motif=motif,
                reference=reference,
                cle=cle,
                remplace_id=remplace,
                annule_id=annule,
                # Sans valeur, le défaut de la colonne ; la base juge l'auteur (H58).
                **({"date_saisie": date_saisie} if date_saisie is not None else {}),
            )
    except IntegrityError as erreur:
        contrainte = _contrainte(erreur)
        if contrainte == CONTRAINTE_STOCK_INITIAL:
            raise RefusMetier("Ce site a déjà son stock initial (H34).") from None
        if contrainte == CONTRAINTE_EMPREINTE:  # import simultané sur un autre site (T165)
            raise RefusMetier(
                "Ce fichier a déjà servi au stock initial d'un autre site (H61)."
            ) from None
        if contrainte != CONTRAINTE_CLE:
            raise
        # Même clé envoyée en même temps sur un autre site : l'index unique a
        # fait attendre ce second envoi, qui relit le geste enregistré.
        deja = operation_deja_enregistree(utilisateur, cle, nature)
        if deja is None:
            raise
        raise _DejaEnregistree(deja) from None

    Mouvement.objects.bulk_create(
        Mouvement(
            operation=operation,
            site_id=ligne.site,
            article_id=ligne.article,
            quantite=ligne.quantite,
            en_transit=ligne.en_transit,
            date_reelle=operation.date_reelle,  # recopiée (ADR 0003)
        )
        for ligne in lignes
    )
    # Relue en base : le premier envoi et un rejeu rendent la même chose (dates en UTC).
    return Enregistrement(
        Operation.objects.get(pk=operation.pk), deja_enregistree=False, stocks=tuple(stocks)
    )


def verrouiller_ensemble(sites: set[int], articles: set[int], soldes: set[tuple[int, int]]) -> None:
    """Prend d'un coup les verrous de plusieurs appels du service dans la même transaction :
    sites, articles puis soldes, chacun trié, comme un appel seul (ADR 0004, T70). Un geste qui
    appelle le service deux fois (« annuler et remplacer », ADR 0020) le fait avant le premier
    appel, pour que les verrous du second ne viennent pas après ceux du premier en désordre.
    Crée les soldes manquants à zéro, comme le service."""
    _verrouiller(Site, sites, "Site inconnu.")
    _verrouiller(Article, articles, "Article inconnu.")
    _verrouiller_soldes(soldes)


def _verrouiller(modele, ids: set[int], inconnu: str) -> dict:
    """Verrou partagé (`FOR SHARE`), trié par id, puis lecture des lignes (T70).

    Un archivage simultané (UPDATE) attend la fin du geste ; deux gestes sur le
    même site ou le même article ne s'attendent pas : l'attente est par solde.
    """
    if not ids:
        return {}
    with connection.cursor() as curseur:
        curseur.execute(
            f"SELECT id FROM {modele._meta.db_table} WHERE id = ANY(%s) ORDER BY id FOR SHARE",
            [sorted(ids)],
        )
        trouves = {ligne[0] for ligne in curseur.fetchall()}
    if trouves != ids:
        raise RefusMetier(inconnu)
    return modele.objects.in_bulk(ids)


def _controler_stock_initial(nature: str, site_operation: int, date_reelle: datetime) -> None:
    """Aucun geste avant le stock initial de son site ; sans stock initial, rien (B7).

    Le stock initial qui compte est le vivant, celui qu'aucun autre ne remplace (ADR 0020).
    Une contre-passation garde la date de son original, déjà jugée : elle n'est pas contrôlée.
    """
    if nature in (Nature.STOCK_INITIAL, Nature.CONTRE_PASSATION):
        return
    initial = (
        Operation.objects.filter(
            site_id=site_operation, nature=Nature.STOCK_INITIAL, remplacee_par__isnull=True
        )
        .values_list("date_reelle", flat=True)
        .first()
    )
    if initial is not None:
        controler_ordre(
            date_reelle, initial, geste=Nature(nature).label, parent="stock initial du site"
        )


def _verrouiller_soldes(couples: set[tuple[int, int]]) -> dict[tuple[int, int], Decimal]:
    """Crée les soldes manquants à zéro, puis les verrouille, triés (site, article).

    La quantité vient du défaut de la colonne ; le déclencheur la tient (ADR 0004).
    """
    if not couples:
        return {}
    tries = sorted(couples)
    sites = [site for site, _ in tries]
    articles = [article for _, article in tries]
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO stock_solde (site_id, article_id) "
            "SELECT * FROM unnest(%s::bigint[], %s::bigint[]) AS c(site_id, article_id) "
            "ORDER BY site_id, article_id "
            "ON CONFLICT (site_id, article_id) DO NOTHING",
            [sites, articles],
        )
        curseur.execute(
            "SELECT site_id, article_id, quantite FROM stock_solde "
            "WHERE (site_id, article_id) IN "
            "(SELECT * FROM unnest(%s::bigint[], %s::bigint[])) "
            "ORDER BY site_id, article_id FOR UPDATE",
            [sites, articles],
        )
        return {(site, article): quantite for site, article, quantite in curseur.fetchall()}


def _refus_de_ligne(
    rang: int, ligne: Ligne, article: Article, erreur: RefusMetier, nommer: bool
) -> dict:
    """Une ligne refusée : son rang (à partir de 1), son article, son site, le pourquoi.

    `disponible`, `manque` et `present_suffit` disaient le stock manquant ; plus aucun refus
    ne les remplit depuis l'ADR 0027. Les clés restent, vides : la forme des erreurs de l'API
    ne change pas ici (T1044, A-30)."""
    return {
        "rang": rang,
        "article_id": article.pk,
        "code": article.code,
        "nom": article.nom,
        "site_id": ligne.site,
        "en_transit": ligne.en_transit,
        "message": f"{article} : {erreur.message}" if nommer else erreur.message,
        "disponible": None,
        "manque": None,
        "present_suffit": None,
    }
