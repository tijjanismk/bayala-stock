"""Le service unique qui enregistre une opération et ses mouvements (ADR 0004, M-3).

Tout geste qui écrit du stock passe par `enregistrer_operation`, dans cet ordre :
1. clé d'idempotence déjà connue : même auteur, l'opération est rendue sans
   rien écrire ; autre auteur, `CleDejaUtilisee` (ADR 0007, T72) ;
2. site de l'opération dans le périmètre en écriture (`exiger_site`, ADR 0002),
   date réelle (`metier.dates`, droits `antidater` et `antidater_long`) ;
3. dans une transaction : verrou de tous les sites touchés, triés par id
   (`FOR NO KEY UPDATE`, T70), puis nouvelle lecture de la clé ; verrou
   partagé des articles ; article ou site de ligne archivé refusé ; ordre des
   dates par rapport au stock initial du site de l'opération (B7) ;
4. soldes manquants créés à zéro, puis verrouillés, triés par site puis
   article (ADR 0004) ; Python n'écrit jamais leur quantité ;
5. chaque retrait hors transit contrôlé à sa date et après (`controler_retrait`,
   T71) ; tous les refus de ligne réunis en un seul `RefusMetier` (T74) ;
6. insertion de l'opération (la base pose `date_saisie`), puis des mouvements,
   qui recopient sa date réelle (ADR 0003) ; le déclencheur tient le solde.

Un geste qui verrouille d'abord autre chose (une commande, ADR 0008) ouvre sa
propre transaction, prend son verrou, appelle ce service, puis écrit ses
lignes de détail dans la même transaction.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from comptes.perimetre import SiteNonAutorise, exiger_site
from metier.dates import controler_date_reelle, controler_ordre
from metier.disponibilite import controler_retrait
from metier.erreurs import RefusMetier
from metier.quantites import exiger_decimal
from metier.referentiels import controler_utilisable
from referentiels.models import Article, Site

from .models import Mouvement, Nature, Operation

CONTRAINTE_CLE = "stock_operation_cle_unique"


@dataclass(frozen=True)
class Ligne:
    """Un mouvement demandé : article, quantité signée, site (celui de l'opération par défaut)."""

    article: int
    quantite: Decimal
    site: int | None = None
    en_transit: bool = False


@dataclass(frozen=True)
class Enregistrement:
    """Ce que rend le service : l'opération, et si elle existait déjà (même clé)."""

    operation: Operation
    deja_enregistree: bool


class CleDejaUtilisee(Exception):
    """La clé désigne le geste d'un autre utilisateur ; l'API la rend en 409 (ADR 0007).

    Le message ne dit rien de ce geste.
    """

    message = "Cette clé désigne déjà un autre geste : rien n'a été enregistré."

    def __init__(self):
        super().__init__(self.message)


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
) -> Enregistrement:
    """Enregistre l'opération et ses mouvements, ou lève l'erreur qui dit pourquoi.

    Erreurs : `SiteNonAutorise` (403), `CleDejaUtilisee` (409), `RefusMetier`
    (saisie refusée ; `details["lignes"]` liste les lignes refusées).
    """
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")
    if nature not in Nature.values:
        raise RefusMetier("Nature d'opération inconnue.", nature=nature)
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        raise SiteNonAutorise()

    deja = _deja_enregistree(utilisateur, cle)
    if deja is not None:
        return deja

    site_operation = exiger_site(utilisateur, site)
    controler_date_reelle(
        date_reelle,
        maintenant or timezone.now(),
        antidater=utilisateur.has_perm("stock.antidater"),
        antidater_long=utilisateur.has_perm("stock.antidater_long"),
    )
    lignes = [_ligne_complete(ligne, site_operation.pk) for ligne in lignes]
    _controler_doublons(lignes)

    try:
        with transaction.atomic():
            return _enregistrer(
                utilisateur, nature, site_operation.pk, date_reelle, cle, lignes, motif, reference
            )
    except _DejaEnregistree as deja:  # sortie de la transaction : rien n'est gardé
        return deja.enregistrement


class _DejaEnregistree(Exception):
    """Lève hors de la transaction le geste trouvé en cours de route : les soldes créés
    à zéro pour lui sont défaits avec elle."""

    def __init__(self, enregistrement: Enregistrement):
        super().__init__()
        self.enregistrement = enregistrement


def _deja_enregistree(utilisateur, cle: UUID) -> Enregistrement | None:
    operation = Operation.objects.filter(cle=cle).first()
    if operation is None:
        return None
    if operation.auteur_id != utilisateur.pk:
        raise CleDejaUtilisee()
    return Enregistrement(operation, deja_enregistree=True)


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def _ligne_complete(ligne: Ligne, site_operation: int) -> Ligne:
    quantite = exiger_decimal(ligne.quantite, "quantité d'un mouvement")
    if quantite == 0:
        raise RefusMetier("Un mouvement a une quantité non nulle.")
    return Ligne(
        article=ligne.article,
        quantite=quantite,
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
) -> Enregistrement:
    sites = _verrouiller_sites({site_operation} | {ligne.site for ligne in lignes})
    if sites[site_operation].archive:  # archivé entre le contrôle et le verrou
        raise SiteNonAutorise()

    # Le second de deux envois simultanés de la même clé attendait le verrou.
    deja = _deja_enregistree(utilisateur, cle)
    if deja is not None:
        raise _DejaEnregistree(deja)

    articles = _verrouiller_articles({ligne.article for ligne in lignes})
    _controler_stock_initial(nature, site_operation, date_reelle)

    refus: list[dict] = []
    utilisables = []
    for ligne in lignes:
        article = articles[ligne.article]
        try:
            controler_utilisable(article.archive, str(article))
            controler_utilisable(sites[ligne.site].archive, str(sites[ligne.site]))
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(article, erreur.message, erreur))
        else:
            utilisables.append(ligne)

    hors_transit = [ligne for ligne in utilisables if not ligne.en_transit]
    soldes = _verrouiller_soldes({(ligne.site, ligne.article) for ligne in hors_transit})
    for ligne in hors_transit:
        if ligne.quantite > 0:
            continue
        try:
            _controler_retrait(ligne, soldes[(ligne.site, ligne.article)], date_reelle)
        except RefusMetier as erreur:
            article = articles[ligne.article]
            refus.append(_refus_de_ligne(article, f"{article} : {erreur.message}", erreur))

    if refus:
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
            )
    except IntegrityError as erreur:
        # Même clé envoyée en même temps sur un autre site : l'index unique a
        # fait attendre ce second envoi, qui relit le geste enregistré.
        if _contrainte(erreur) != CONTRAINTE_CLE:
            raise
        deja = _deja_enregistree(utilisateur, cle)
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
    return Enregistrement(operation, deja_enregistree=False)


def _verrouiller_sites(ids: set[int]) -> dict[int, Site]:
    """`FOR NO KEY UPDATE` triés par id : bloque l'archivage et les autres
    écritures du service sur ces sites, pas les clés étrangères qui les citent (T70)."""
    sites = {
        site.pk: site
        for site in Site.objects.select_for_update(no_key=True).filter(pk__in=ids).order_by("pk")
    }
    if len(sites) != len(ids):
        raise RefusMetier("Site inconnu.")
    return sites


def _verrouiller_articles(ids: set[int]) -> dict[int, Article]:
    """Verrou partagé, trié par id : un archivage simultané attend la fin du geste."""
    if not ids:
        return {}
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT id FROM referentiels_article WHERE id = ANY(%s) ORDER BY id FOR SHARE",
            [sorted(ids)],
        )
        trouves = {ligne[0] for ligne in curseur.fetchall()}
    if trouves != ids:
        raise RefusMetier("Article inconnu.")
    return Article.objects.in_bulk(ids)


def _controler_stock_initial(nature: str, site_operation: int, date_reelle: datetime) -> None:
    """Aucun geste avant le stock initial de son site ; sans stock initial, rien (B7)."""
    if nature == Nature.STOCK_INITIAL:
        return
    initial = (
        Operation.objects.filter(site_id=site_operation, nature=Nature.STOCK_INITIAL)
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


def _controler_retrait(ligne: Ligne, solde: Decimal, date_reelle: datetime) -> None:
    """Stock à l'instant du retrait = solde verrouillé − mouvements postérieurs (T71)."""
    posterieurs = list(
        Mouvement.objects.filter(
            site_id=ligne.site,
            article_id=ligne.article,
            en_transit=False,
            date_reelle__gt=date_reelle,
        )
        .order_by("date_reelle", "id")
        .values_list("quantite", flat=True)
    )
    stock_a_la_date = solde - sum(posterieurs, Decimal(0))
    controler_retrait(stock_a_la_date, posterieurs, -ligne.quantite)


def _refus_de_ligne(article: Article, message: str, erreur: RefusMetier) -> dict:
    return {
        "article_id": article.pk,
        "code": article.code,
        "nom": article.nom,
        "message": message,
        "disponible": erreur.details.get("disponible"),
        "manque": erreur.details.get("manque"),
    }
