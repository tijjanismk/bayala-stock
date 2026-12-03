"""Services qui créent et modifient une commande (M-6, M-21 ; H6, H36, H51 ; ADR 0007, 0008,
0022).

Chaque ligne porte son site : le magasin de la commande ou l'un de ses dépôts (ADR 0022),
jamais un magasin qui ne vend pas son propre stock (ADR 0023 ; la base le refuse aussi,
`commandes/0010`). Un site omis vaut le site par défaut (`site_par_defaut`, ADR 0023) : le
magasin s'il vend son stock, sinon son seul dépôt non archivé, sinon la ligne est refusée
(« indiquez l'entrepôt ») ; un article seul désigne sa ligne tant qu'il n'est que sur une
ligne, et sur plusieurs le site est exigé, jamais deviné (T580, T581).

Création (`creer_commande`), dans cet ordre (comme les gestes de stock, T72, T77) :
1. clé déjà connue : même auteur, la commande est rendue sans rien écrire ; autre
   auteur, `CleDejaUtilisee` (ADR 0007) ; ce rejeu passe avant tout contrôle ;
2. droit `commandes.saisir_commande` (`RefusMetier` avec `details["droit"]` ; un
   utilisateur inactif n'a aucun droit) ; clé qui n'est pas un UUID refusée ;
3. saisie : magasin dans le périmètre en écriture (`exiger_site`, ADR 0002),
   date réelle (H35 avec les droits `stock.antidater` et `stock.antidater_long`,
   sans B7 : une commande ne bouge pas de stock), lignes lues une à une (id
   d'article entier, id de site, couple (article, site) une fois, quantité par
   `lire_quantite`), au moins une ligne (H51) ; date de saisie donnée par un
   superutilisateur seul (H58, `controler_date_saisie`), sans route ni écran ;
4. dans une transaction : verrou partagé du client, des sites (le magasin et les sites
   des lignes, triés), puis des articles triés (`FOR SHARE`, T81) : un archivage
   simultané attend la fin de la création ; client archivé, dépôt refusés ; articles
   et sites inconnus ou archivés, site qui n'est ni le magasin ni l'un de ses dépôts,
   refusés ligne par ligne (`details["lignes"]`, clés de T74) ;
5. insertion de la commande (la base pose `date_saisie`, sauf celle d'un
   superutilisateur, déclencheur de `commandes/0005`), puis de ses lignes ; ni
   l'une ni les autres ne vont au journal (ADR 0005, T80).

Modification (`ajouter_ligne`, `changer_quantite`, `changer_site`, `retirer_ligne`) : droit, puis
`verrouiller_commande` (la porte commune à tout geste sur une commande, M-7 à M-9
compris : `FOR UPDATE` d'abord, ADR 0008, B10), puis `refuser_si_figee` (la base le
refuse aussi). Chaque modification va au journal, avec avant et après.

L'auteur du journal est posé pour la transaction (`set_config(..., true)`, T82) :
dans une requête, le middleware l'a déjà posé au même utilisateur et rien ne
change ; hors requête (console, test), le service signe quand même ses écritures.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import NamedTuple
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import DecimalField, Max, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from audit.middleware import REGLAGE as REGLAGE_AUTEUR
from comptes.perimetre import SiteArchive, SiteNonAutorise, exiger_site
from metier.commandes import (
    controler_au_moins_une_ligne,
    controler_ligne_une_fois,
    controler_magasin,
    controler_retour,
    controler_retrait_de_ligne,
    controler_site_de_ligne,
    designer_ligne,
    designer_ligne_a_livrer,
    lire_reference,
    reste_a_livrer,
)
from metier.dates import controler_date_reelle, controler_date_saisie
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from metier.referentiels import controler_site_de_vente, controler_utilisable, site_par_defaut
from referentiels.models import Article, Client, Site
from stock.gestes import exiger_droit
from stock.models import QUANTITE
from stock.services import CleDejaUtilisee

from .models import (
    Annulation,
    Commande,
    LigneAnnulation,
    LigneCommande,
    LigneLivraison,
    LigneRetour,
    Livraison,
)

DROIT = "commandes.saisir_commande"
GESTE = "de saisir ou de modifier une commande"
CONTRAINTE_CLE = "commandes_commande_cle_unique"
REGLAGE_NAISSANTE = "bayala.commande_naissante"  # lu par audit_journaliser() (T80)

__all__ = [
    "CleDejaUtilisee",
    "Cumuls",
    "CommandeFigee",
    "Creation",
    "LigneDemandee",
    "ajouter_ligne",
    "changer_quantite",
    "changer_reference",
    "changer_site",
    "commande_deja_enregistree",
    "creer_commande",
    "cumuls_par_ligne",
    "designer_lignes_a_livrer",
    "lire_lignes_designees",
    "figer_et_solder",
    "lignes_dans_la_livraison",
    "lignes_dans_le_reste",
    "retenir_dans_le_reste",
    "GroupeDeLignes",
    "LigneDesignee",
    "refuser_si_figee",
    "restes_a_livrer",
    "retirer_ligne",
    "sommes_annulees",
    "sommes_livrees",
    "sommes_reprises",
    "sommes_retournees",
    "verrouiller_commande",
]


@dataclass(frozen=True)
class LigneDemandee:
    """Une ligne saisie, telle quelle : l'id de l'article (entier), la quantité (chaîne,
    entier ou `Decimal`, lue par `lire_quantite`) et l'id du site de la ligne (entier ;
    absent, le site par défaut, T580, ADR 0023)."""

    article: object
    quantite: object
    site: object = None


@dataclass(frozen=True)
class Creation:
    """Ce que rend la création : la commande relue en base, et si elle existait déjà."""

    commande: Commande
    deja_enregistree: bool


class CommandeFigee(RefusMetier):
    """Modification d'une commande figée (H6, ADR 0008) ; l'API la rend en 409 (T192)."""


class _DejaEnregistree(Exception):
    """Sort de la transaction la commande trouvée en cours de route : rien n'est gardé."""

    def __init__(self, creation: Creation):
        super().__init__()
        self.creation = creation


def _est_id(valeur: object) -> bool:
    """Un id est un entier, jamais un booléen ni une chaîne (comme `stock/gestes`)."""
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def _identifiant(valeur: object, inconnu: str) -> int:
    if not _est_id(valeur):
        raise RefusMetier(inconnu)
    return valeur


def _poser_reglage(nom: str, valeur: str) -> None:
    """Réglage de session local à la transaction en cours (défait avec elle)."""
    with connection.cursor() as curseur:
        curseur.execute("SELECT set_config(%s, %s, true)", [nom, valeur])


def commande_deja_enregistree(utilisateur, cle: object) -> Creation | None:
    """La commande de cette clé si elle existe, ou `None` ; `CleDejaUtilisee` si elle est
    d'un autre auteur (ADR 0007). Une clé qui n'est pas un UUID, ou un utilisateur
    inactif, n'est pas relu : le contrôle qui suit les refuse."""
    if not isinstance(cle, UUID) or not utilisateur.is_authenticated or not utilisateur.is_active:
        return None
    commande = Commande.objects.filter(cle=cle).first()
    if commande is None:
        return None
    if commande.auteur_id != utilisateur.pk:
        raise CleDejaUtilisee()
    return Creation(commande, deja_enregistree=True)


def creer_commande(
    utilisateur,
    *,
    client: Client | int,
    magasin: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: list[LigneDemandee],
    reference: object = None,
    maintenant: datetime | None = None,
    date_saisie: datetime | None = None,
) -> Creation:
    """Crée la commande et ses lignes, ou lève l'erreur qui dit pourquoi.

    `reference` : texte libre de 50 caractères au plus, bords retirés, vide → aucune
    (ADR 0019).
    `date_saisie` : réservée à un superutilisateur (reprise de données, réparation ;
    H58) ; absente, la base pose l'heure de l'insertion.

    Erreurs : `RefusMetier` (droit absent : `details["droit"]` ; saisie refusée :
    `details["lignes"]` pour les lignes), `SiteNonAutorise` (403),
    `CleDejaUtilisee` (409).
    """
    deja = commande_deja_enregistree(utilisateur, cle)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT, GESTE)
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")

    site = exiger_site(utilisateur, magasin)
    instant = maintenant or timezone.now()
    controler_date_reelle(
        date_reelle,
        instant,
        antidater=utilisateur.has_perm("stock.antidater"),
        antidater_long=utilisateur.has_perm("stock.antidater_long"),
    )
    if date_saisie is not None:
        if not utilisateur.is_superuser:  # inactif : refusé plus haut
            raise RefusMetier(
                "Seul un superutilisateur donne la date de saisie d'une commande (H58)."
            )
        controler_date_saisie(date_saisie, date_reelle, instant)
    client_id = _identifiant(client.pk if isinstance(client, Client) else client, "Client inconnu.")
    texte = lire_reference(reference)
    lues = _lire_lignes(list(lignes), site)

    try:
        with transaction.atomic():
            return _creer(
                utilisateur, client_id, site.pk, date_reelle, cle, lues, date_saisie, texte
            )
    except _DejaEnregistree as trouvee:
        return trouvee.creation


def _lire_lignes(lignes: list, magasin: Site) -> list[tuple[int, int, int, Decimal]]:
    """Lit les lignes en (rang, id de l'article, id du site, quantité) ; réunit tous les
    refus : ligne mal formée ou article inconnu, site mal formé, site omis sans site par
    défaut (ADR 0023), couple (article, site) en double (H36, ADR 0022), quantité refusée.
    Un site omis est le site par défaut (T580, ADR 0023), lu avant les verrous : le site
    retenu est jugé de nouveau sous verrou (`_creer`)."""
    controler_au_moins_une_ligne(len(lignes))
    defaut = None
    articles = Article.objects.in_bulk(
        {
            ligne.article
            for ligne in lignes
            if isinstance(ligne, LigneDemandee) and _est_id(ligne.article)
        }
    )
    refus: list[dict] = []
    lues: list[tuple[int, int, int, Decimal]] = []
    vus: set[tuple[int, int]] = set()
    for rang, ligne in enumerate(lignes, start=1):
        article = None
        site_id = None
        if isinstance(ligne, LigneDemandee) and _est_id(ligne.article):
            article = articles.get(ligne.article)
            site_id = ligne.site
        if site_id is None:
            if defaut is None:
                defaut = _site_par_defaut(magasin)
            site_id = None if isinstance(defaut, RefusMetier) else defaut
        try:
            if article is None:
                raise RefusMetier("Article inconnu.")
            if site_id is None:
                raise defaut
            if not _est_id(site_id):
                raise RefusMetier("Site inconnu.")
            controler_ligne_une_fois(article.pk, site_id, vus)
            vus.add((article.pk, site_id))
            lues.append((rang, article.pk, site_id, lire_quantite(ligne.quantite)))
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, article, site_id, erreur))
    _lever(refus)
    return lues


def _creer(
    utilisateur,
    client_id: int,
    magasin_id: int,
    date_reelle: datetime,
    cle: UUID,
    lues: list[tuple[int, int, int, Decimal]],
    date_saisie: datetime | None,
    reference: str | None,
) -> Creation:
    clients = _verrouiller(Client, {client_id})
    if client_id not in clients:
        raise RefusMetier("Client inconnu.")
    client = clients[client_id]
    sites = _verrouiller(Site, {magasin_id, *(site for _, _, site, _ in lues)})
    magasin = sites.get(magasin_id)
    if magasin is None:
        raise SiteNonAutorise()
    if magasin.archive:  # archivé entre le contrôle et le verrou (T130)
        raise SiteArchive()
    articles = _verrouiller(Article, {article for _, article, _, _ in lues})
    controler_utilisable(client.archive, str(client))
    controler_magasin(magasin.nature == Site.Nature.MAGASIN, str(magasin))

    refus = []
    for rang, article_id, site_id, _ in lues:
        article = articles.get(article_id)
        try:
            if article is None:
                raise RefusMetier("Article inconnu.")
            controler_utilisable(article.archive, str(article))
            _controler_site(sites.get(site_id), site_id, magasin)
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, article, site_id, erreur))
    _lever(refus)

    _poser_reglage(REGLAGE_AUTEUR, str(utilisateur.pk))
    try:
        with transaction.atomic():
            commande = Commande.objects.create(
                client_id=client_id,
                magasin_id=magasin_id,
                auteur=utilisateur,
                date_reelle=date_reelle,
                cle=cle,
                reference=reference,
                **({} if date_saisie is None else {"date_saisie": date_saisie}),
            )
    except IntegrityError as erreur:
        if _contrainte(erreur) != CONTRAINTE_CLE:
            raise
        # Même clé envoyée en même temps : l'index unique a fait attendre ce second
        # envoi, qui relit la commande enregistrée (ou apprend qu'elle est à un autre).
        deja = commande_deja_enregistree(utilisateur, cle)
        if deja is None:
            raise
        raise _DejaEnregistree(deja) from None

    LigneCommande.objects.bulk_create(
        LigneCommande(commande=commande, article_id=article_id, site_id=site_id, quantite=quantite)
        for _, article_id, site_id, quantite in lues
    )
    # Les lignes suivantes, même dans cette transaction, sont des modifications (T80).
    _poser_reglage(REGLAGE_NAISSANTE, "")
    return Creation(Commande.objects.get(pk=commande.pk), deja_enregistree=False)


def _site_par_defaut(magasin: Site) -> int | RefusMetier:
    """Le site d'une ligne envoyée sans site (ADR 0023, T640), ou le refus qui le dit ;
    pour un site qui n'est pas un magasin, lui-même (refusé plus loin)."""
    depots = list(magasin.depots.filter(archive=False).order_by("pk").values_list("pk", flat=True))
    try:
        return site_par_defaut(magasin.pk, magasin.vend_son_stock, depots)
    except RefusMetier as refus:
        return refus


def _controler_site(site: Site | None, site_id: int, magasin: Site) -> None:
    """Le site d'une ligne existe, n'est pas archivé, est le magasin de la commande ou
    l'un de ses dépôts (ADR 0022), et pas un magasin qui ne vend pas son propre stock
    (ADR 0023) ; la base le refuse aussi (`commandes/0008`, `0010`)."""
    if site is None:
        raise RefusMetier("Site inconnu.")
    controler_utilisable(site.archive, str(site))
    controler_site_de_ligne(site.pk, site.magasin_id, magasin.pk, str(magasin))
    controler_site_de_vente(str(site), site.nature, site.vend_son_stock)


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def _verrouiller(modele, ids: set[int]) -> dict:
    """Verrou partagé (`FOR SHARE`), trié par id, puis lecture de ce qui existe (T70)."""
    with connection.cursor() as curseur:
        curseur.execute(
            f"SELECT id FROM {modele._meta.db_table} WHERE id = ANY(%s) ORDER BY id FOR SHARE",
            [sorted(ids)],
        )
        trouves = [ligne[0] for ligne in curseur.fetchall()]
    return modele.objects.in_bulk(trouves)


def _refus_de_ligne(rang: int, article: Article | None, site_id: int, erreur: RefusMetier) -> dict:
    """Mêmes clés que les refus de ligne du stock (T74, `stock/gestes`)."""
    return {
        "rang": rang,
        "article_id": article.pk if article else None,
        "code": article.code if article else None,
        "nom": article.nom if article else None,
        "site_id": site_id,
        "en_transit": False,
        "message": erreur.message,
        "disponible": None,
        "manque": None,
        "present_suffit": None,
    }


def _lever(refus: list[dict]) -> None:
    if refus:
        refus.sort(key=lambda ligne: ligne["rang"])
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)


# La porte de tout geste sur une commande existante (ADR 0008, B10).


def verrouiller_commande(utilisateur, commande: Commande | int) -> Commande:
    """Verrouille la commande (`SELECT … FOR UPDATE`), en premier, puis exige son magasin
    dans le périmètre en écriture ; pose l'auteur du journal et vide
    `bayala.commande_naissante` pour la transaction : tout ce qui suit est journalisé.

    À appeler dans une transaction ouverte, droit du geste déjà jugé ; c'est la porte
    de M-7, M-8 et M-9 avant de poser `figee_le` (ADR 0008). Ne juge pas l'état figé
    (`refuser_si_figee`). Erreurs : `RefusMetier` (« Commande inconnue. »),
    `SiteNonAutorise`.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("verrouiller_commande s'appelle dans une transaction.")
    commande_id = _identifiant(
        commande.pk if isinstance(commande, Commande) else commande, "Commande inconnue."
    )
    trouvee = Commande.objects.select_for_update().filter(pk=commande_id).first()
    if trouvee is None:
        raise RefusMetier("Commande inconnue.")
    exiger_site(utilisateur, trouvee.magasin_id)
    _poser_reglage(REGLAGE_AUTEUR, str(utilisateur.pk))
    _poser_reglage(REGLAGE_NAISSANTE, "")
    return trouvee


def refuser_si_figee(commande: Commande) -> None:
    """Une commande figée ne se modifie plus (H6) ; la base le refuse aussi (B9)."""
    if commande.figee_le is not None:
        raise CommandeFigee(
            f"La {commande} est figée : elle ne se modifie plus. "
            "Un besoin en plus passe par une nouvelle commande (H6)."
        )


def _ouvrir(utilisateur, commande: Commande | int) -> Commande:
    commande = verrouiller_commande(utilisateur, commande)
    refuser_si_figee(commande)
    return commande


def _majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


def _ligne(commande: Commande, article: object, site: object = None) -> LigneCommande:
    """La ligne (article, site) de la commande ; sans site, la ligne unique de l'article
    (plusieurs lignes : le site est exigé, `designer_ligne`)."""
    article_id = _identifiant(article, "Article inconnu.")
    lignes = {
        ligne.site_id: ligne
        for ligne in LigneCommande.objects.select_related("article", "site").filter(
            commande=commande, article_id=article_id
        )
    }
    try:
        return lignes[designer_ligne(list(lignes), site)]
    except RefusMetier as erreur:
        raise RefusMetier(_majuscule(erreur.message), **erreur.details) from None


def _site_de_la_ligne(commande: Commande, site: object) -> Site:
    """Le site d'une ligne ajoutée ou déplacée : verrou partagé (T70), puis mêmes
    contrôles qu'à la création (`_controler_site`) ; omis, le site par défaut (T580,
    ADR 0023)."""
    if site is None:
        site = _site_par_defaut(commande.magasin)
        if isinstance(site, RefusMetier):
            raise site
    site_id = _identifiant(site, "Site inconnu.")
    obj = _verrouiller(Site, {site_id}).get(site_id)
    _controler_site(obj, site_id, commande.magasin)
    return obj


def ajouter_ligne(
    utilisateur,
    commande: Commande | int,
    *,
    article: object,
    quantite: object,
    site: object = None,
) -> LigneCommande:
    """Ajoute un article, à un site, à une commande non figée ; le même article au même
    site est refusé : on change la quantité de sa ligne (H36, ADR 0022). Site omis : le
    site par défaut (ADR 0023)."""
    exiger_droit(utilisateur, DROIT, GESTE)
    article_id = _identifiant(article, "Article inconnu.")
    quantite = lire_quantite(quantite)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        site_obj = _site_de_la_ligne(commande, site)
        article_obj = _verrouiller(Article, {article_id}).get(article_id)
        if article_obj is None:
            raise RefusMetier("Article inconnu.")
        controler_utilisable(article_obj.archive, str(article_obj))
        try:
            controler_ligne_une_fois(
                article_obj.pk,
                site_obj.pk,
                set(
                    LigneCommande.objects.filter(
                        commande=commande, article=article_obj
                    ).values_list("article_id", "site_id")
                ),
            )
        except RefusMetier:
            raise RefusMetier(
                f"« {article_obj} » est déjà dans la commande à « {site_obj} » : "
                "changez la quantité de sa ligne (H36, ADR 0022).",
                article_id=article_obj.pk,
                site_id=site_obj.pk,
            ) from None
        return LigneCommande.objects.create(
            commande=commande, article=article_obj, site=site_obj, quantite=quantite
        )


def changer_quantite(
    utilisateur,
    commande: Commande | int,
    *,
    article: object,
    quantite: object,
    site: object = None,
) -> LigneCommande:
    """Change la quantité d'une ligne (article, site) ; la même quantité n'écrit rien."""
    exiger_droit(utilisateur, DROIT, GESTE)
    _identifiant(article, "Article inconnu.")
    quantite = lire_quantite(quantite)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article, site)
        if ligne.quantite != quantite:
            ligne.quantite = quantite
            ligne.save(update_fields=["quantite"])
        return ligne


def changer_site(
    utilisateur, commande: Commande | int, *, article: object, vers: object, site: object = None
) -> LigneCommande:
    """Déplace une ligne (article, site) vers un autre site du magasin ou de ses dépôts,
    tant que la commande n'est pas figée (ADR 0022) ; le même site n'écrit rien ; un site
    où l'article a déjà sa ligne est refusé (H36). `site` omis : la ligne unique de
    l'article. Après le figeage, le site d'une ligne ne change plus ; une livraison déjà
    faite d'un autre site se remplace (ADR 0020)."""
    exiger_droit(utilisateur, DROIT, GESTE)
    _identifiant(article, "Article inconnu.")
    _identifiant(vers, "Site inconnu.")
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article, site)
        site_obj = _site_de_la_ligne(commande, vers)
        if ligne.site_id == site_obj.pk:
            return ligne
        if LigneCommande.objects.filter(
            commande=commande, article_id=ligne.article_id, site=site_obj
        ).exists():
            raise RefusMetier(
                f"« {ligne.article} » est déjà dans la commande à « {site_obj} » : "
                "changez la quantité de sa ligne (H36, ADR 0022).",
                article_id=ligne.article_id,
                site_id=site_obj.pk,
            )
        ligne.site = site_obj
        ligne.save(update_fields=["site"])
        return ligne


def retirer_ligne(
    utilisateur, commande: Commande | int, *, article: object, site: object = None
) -> None:
    """Retire une ligne (article, site) d'une commande non figée ; jamais la dernière
    (H51)."""
    exiger_droit(utilisateur, DROIT, GESTE)
    _identifiant(article, "Article inconnu.")
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article, site)
        controler_retrait_de_ligne(LigneCommande.objects.filter(commande=commande).count())
        ligne.delete()


def changer_reference(utilisateur, commande: Commande | int, reference: object) -> Commande:
    """Pose, change ou efface (vide → aucune) la référence de la commande (ADR 0019).

    Tant que la commande n'est pas figée : comme le reste, avec le droit de saisir une
    commande. Figée : le superutilisateur actif seul (ADR 0020). La même valeur n'écrit
    rien ; tout changement va au journal d'audit, avant et après, au nom de l'utilisateur.

    Erreurs : `RefusMetier` (droit absent ou commande figée sans superutilisateur :
    `details["droit"]` ; référence refusée ; commande inconnue), `SiteNonAutorise`.
    """
    texte = lire_reference(reference)
    exiger_droit(utilisateur, DROIT, GESTE)
    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, commande)
        if commande.figee_le is not None and not (
            utilisateur.is_superuser and utilisateur.is_active
        ):
            raise RefusMetier(
                f"La {commande} est figée : seul un superutilisateur change sa référence "
                "(ADR 0019, 0020).",
                droit="superutilisateur",
            )
        if commande.reference != texte:
            commande.reference = texte
            commande.save(update_fields=["reference"])
        return commande


# Le détail qui porte l'opération de chaque table de lignes (M-19).
DETAIL_DE = {
    "LigneLivraison": "livraison",
    "LigneAnnulation": "annulation",
    "LigneRetour": "retour",
}


def _somme_par_ligne(
    modele,
    lien: str = "ligne_commande",
    *,
    via: str | None = None,
    sauf: Iterable[int] = (),
    **filtre,
) -> Coalesce:
    """Somme des quantités de `modele` (lignes de livraison, d'annulation, de retour) liées
    par `lien` à la ligne extérieure (`OuterRef("pk")`), restreintes par `filtre`, par
    sous-requête corrélée (zéro si rien).

    Seuls les documents vivants comptent (ADR 0020, M-19) : `via` est le détail qui porte
    l'opération (`livraison`, `annulation`, `retour` ; celui du modèle par défaut, ce qui
    garde les appels de `rapports/`) ; un document que le superutilisateur a
    remplacé garde ses lignes, mais ne compte plus. `sauf` : ids d'opérations qu'on
    écarte aussi, ceux d'un geste de remplacement qui n'a pas encore écrit ses liens.

    Une sous-requête par cumul, jamais deux `Sum` sur deux relations inverses dans le
    même `annotate` : la jointure multiplierait les lignes et gonflerait les sommes."""
    via = via or DETAIL_DE[modele.__name__]
    somme = (
        modele.objects.filter(**{lien: OuterRef("pk")}, **filtre)
        .filter(**{f"{via}__operation__remplacee_par__isnull": True})
        .exclude(**{f"{via}_id__in": list(sauf)})
        .values(lien)
        .annotate(total=Sum("quantite"))
        .values("total")
    )
    return Coalesce(
        Subquery(somme, output_field=DecimalField(**QUANTITE)),
        Value(Decimal("0")),
        output_field=DecimalField(**QUANTITE),
    )


def _livre_par_ligne(sauf: Iterable[int] = ()) -> Coalesce:
    """Livré d'une ligne de commande (M-7), livraisons vivantes."""
    return _somme_par_ligne(LigneLivraison, via="livraison", sauf=sauf)


def _annule_par_ligne(sauf: Iterable[int] = ()) -> Coalesce:
    """Annulé d'une ligne de commande (M-8), annulations vivantes."""
    return _somme_par_ligne(LigneAnnulation, via="annulation", sauf=sauf)


def _repris_par_ligne(sauf: Iterable[int] = ()) -> Coalesce:
    """Repris pour erreur d'une ligne de commande (M-9, B12, H42) : lignes de retour vivants
    de cause `erreur_saisie` de ses lignes de livraison ; un retour `client` n'y entre pas."""
    return _somme_par_ligne(
        LigneRetour,
        "ligne_livraison__ligne_commande",
        via="retour",
        sauf=sauf,
        retour__cause="erreur_saisie",
    )


def _par_ligne(commande: Commande | int, somme: Coalesce) -> dict[int, Decimal]:
    commande_id = commande.pk if isinstance(commande, Commande) else commande
    lignes = LigneCommande.objects.filter(commande_id=commande_id).annotate(total=somme)
    return {ligne.pk: ligne.total for ligne in lignes}


def sommes_livrees(commande: Commande | int) -> dict[int, Decimal]:
    """Livré de chaque ligne de la commande, par id de ligne de commande (zéro si rien).

    Juste sous le verrou de la commande (`verrouiller_commande`, ADR 0008) : aucune
    livraison de cette commande ne s'enregistre alors en même temps. Sert à M-8 et M-9.
    """
    return _par_ligne(commande, _livre_par_ligne())


def sommes_annulees(commande: Commande | int) -> dict[int, Decimal]:
    """Annulé de chaque ligne de la commande, par id de ligne de commande (zéro si rien) ;
    juste sous le verrou de la commande, comme `sommes_livrees`."""
    return _par_ligne(commande, _annule_par_ligne())


def sommes_reprises(commande: Commande | int) -> dict[int, Decimal]:
    """Repris pour erreur de chaque ligne de la commande (retours de cause
    `erreur_saisie`), par id de ligne de commande (zéro si rien) ; juste sous le verrou de
    la commande, comme `sommes_livrees`."""
    return _par_ligne(commande, _repris_par_ligne())


class Cumuls(NamedTuple):
    """Ce qu'une ligne de commande a de commandé, livré, annulé et repris pour erreur."""

    commande: Decimal
    livre: Decimal
    annule: Decimal
    repris: Decimal


def cumuls_par_ligne(commande: Commande | int, *, sauf: Iterable[int] = ()) -> dict[int, Cumuls]:
    """Les cumuls de chaque ligne, par id de ligne, sans jugement : documents vivants, moins
    ceux de `sauf` (un remplacement en cours, M-19). Contrairement à `restes_a_livrer`, un
    état intermédiaire incohérent (repris au-delà du livré, reste négatif) ne lève rien : le
    remplacement juge l'état final."""
    commande_id = commande.pk if isinstance(commande, Commande) else commande
    sauf = list(sauf)
    lignes = LigneCommande.objects.filter(commande_id=commande_id).annotate(
        livre=_livre_par_ligne(sauf),
        annule=_annule_par_ligne(sauf),
        repris=_repris_par_ligne(sauf),
    )
    return {
        ligne.pk: Cumuls(ligne.quantite, ligne.livre, ligne.annule, ligne.repris)
        for ligne in lignes
    }


def restes_a_livrer(commande: Commande | int, *, sauf: Iterable[int] = ()) -> dict[int, Decimal]:
    """Reste à livrer de chaque ligne, par id de ligne de commande (B12, ADR 0022), en une
    seule requête : un article sorti de deux sites a deux lignes, chacune avec son reste.

    Livré (M-7), annulé (M-8) et repris pour erreur (M-9) : une sous-requête corrélée
    chacun, à lire sous le verrou de la commande pour décider d'un geste. Sans geste, le
    reste vaut la quantité commandée. Documents remplacés écartés (ADR 0020) ; `sauf` :
    ids d'opérations qu'un remplacement en cours écarte avant d'avoir écrit son lien (M-19).
    """
    commande_id = commande.pk if isinstance(commande, Commande) else commande
    sauf = list(sauf)
    lignes = LigneCommande.objects.filter(commande_id=commande_id).annotate(
        livre=_livre_par_ligne(sauf),
        annule=_annule_par_ligne(sauf),
        repris=_repris_par_ligne(sauf),
    )
    return {
        ligne.pk: reste_a_livrer(
            commande=ligne.quantite,
            livre=ligne.livre,
            repris_pour_erreur=ligne.repris,
            annule=ligne.annule,
        )
        for ligne in lignes
    }


@dataclass(frozen=True)
class LigneDesignee:
    """Une ligne demandée par un geste : l'id de l'article, la quantité lue, et le site de
    la ligne si le geste le dit (sinon la ligne unique de l'article, T581)."""

    article: int
    quantite: Decimal
    site: int | None = None


def lire_lignes_designees(
    lignes: Iterable, lire: Callable[[object], Decimal], aucune: str
) -> list[LigneDesignee]:
    """Lit des (id de l'article, quantité) ou (id de l'article, quantité, id du site de la
    ligne) en lignes désignées ; tous les refus réunis à la forme de T74 (`details["lignes"]`,
    rangs à partir de 1) : ligne mal formée, article inconnu, site mal formé, quantité
    refusée, même couple (article, site) en double."""
    paires = list(lignes)
    if not paires:
        raise RefusMetier(aucune)
    ids = {
        p[0] for p in paires if isinstance(p, tuple | list) and len(p) in (2, 3) and _est_id(p[0])
    }
    articles = Article.objects.in_bulk(ids)
    refus: list[dict] = []
    lues: list[LigneDesignee] = []
    vus: set[tuple[int, int | None]] = set()
    for rang, paire in enumerate(paires, start=1):
        article = None
        site_id = None
        try:
            if not isinstance(paire, tuple | list) or len(paire) not in (2, 3):
                raise RefusMetier("Une ligne porte un article, une quantité et, au choix, un site.")
            article = articles.get(paire[0]) if _est_id(paire[0]) else None
            if article is None:
                raise RefusMetier("Article inconnu.")
            site_id = paire[2] if len(paire) == 3 else None
            if site_id is not None and not _est_id(site_id):
                raise RefusMetier(f"{article} : site inconnu.")
            if (article.pk, site_id) in vus:
                raise RefusMetier(
                    f"{article} : un article ne figure qu'une fois par site dans un geste (B8)."
                )
            vus.add((article.pk, site_id))
            try:
                quantite = lire(paire[1])
            except RefusMetier as erreur:
                raise RefusMetier(f"{article} : {erreur.message}") from None
            lues.append(LigneDesignee(article.pk, quantite, site_id))
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, article, site_id, erreur))
    _lever(refus)
    return lues


def _index_des_lignes(commande: Commande) -> dict[int, dict[int, LigneCommande]]:
    """Les lignes de la commande par article puis par site."""
    index: dict[int, dict[int, LigneCommande]] = {}
    for ligne in commande.lignes.all():
        index.setdefault(ligne.article_id, {})[ligne.site_id] = ligne
    return index


def lignes_dans_le_reste(
    commande: Commande,
    lues: list[LigneDesignee],
    controler: Callable[[Decimal, Decimal], None],
    *,
    restes: dict[int, Decimal] | None = None,
) -> list[tuple[LigneCommande, Decimal]]:
    """Pour un geste sur une commande verrouillée qui désigne ses lignes (annuler) : chaque
    ligne désignée (`lire_lignes_designees`) devient (ligne de commande, quantité) ; la
    ligne est celle de l'article au site demandé, ou la ligne unique de l'article sans
    site (`designer_ligne`) ; une ligne au plus une fois par geste ; la quantité au plus
    égale au reste de la ligne (`controler(reste, quantité)`, reste lu sous le verrou par
    `restes_a_livrer`, ou `restes` quand un remplacement les a déjà lus sans ses originaux,
    M-19). Tous les refus sont réunis à la forme de T74."""
    index = _index_des_lignes(commande)
    articles = Article.objects.in_bulk({demandee.article for demandee in lues})
    if restes is None:
        restes = restes_a_livrer(commande)
    refus: list[dict] = []
    retenues: list[tuple[LigneCommande, Decimal]] = []
    vues: set[int] = set()
    for rang, demandee in enumerate(lues, start=1):
        article = articles[demandee.article]  # existe : lu par `lire_lignes_designees`
        par_site = index.get(demandee.article, {})
        site_id = demandee.site
        try:
            site_id = designer_ligne(list(par_site), demandee.site)
            ligne = par_site[site_id]
            if ligne.pk in vues:
                raise RefusMetier("cette ligne figure déjà dans le geste.")
            controler(restes[ligne.pk], demandee.quantite)
        except RefusMetier as erreur:
            message = RefusMetier(f"{article} : {erreur.message}")
            refus.append(_refus_de_ligne(rang, article, site_id, message))
        else:
            vues.add(ligne.pk)
            retenues.append((ligne, demandee.quantite))
    _lever(refus)
    return retenues


@dataclass(frozen=True)
class GroupeDeLignes:
    """Les lignes d'un geste de livraison qui partent d'un même site ; `rang_depart` : rang
    de sa première ligne dans la saisie du geste (T74)."""

    site_id: int | None
    rang_depart: int
    lues: list
    sites: list = ()  # site de la ligne servie, par ligne de `lues` ; `None` : non précisé


def designer_lignes_a_livrer(
    commande: Commande, groupes: list[GroupeDeLignes]
) -> dict[int | None, list[tuple[int, LigneCommande, Decimal]]]:
    """Pour une livraison (commande verrouillée) : chaque (article, quantité) d'un site
    de départ devient (rang, ligne de commande, quantité). La ligne est celle de l'article
    à ce site ; à défaut, la ligne unique de l'article, livrée d'un autre site (la
    décision et le motif sont à `livrer_depuis_sites`, `designer_ligne_a_livrer`) ; ou la
    ligne que `groupe.sites` désigne par son site (`designer_ligne`). Rend
    {site de départ : [(rang, ligne, quantité)]}, tous les refus réunis (T74)."""
    index = _index_des_lignes(commande)
    articles = Article.objects.in_bulk(
        {demandee.article for groupe in groupes for demandee in groupe.lues}
    )
    refus: list[dict] = []
    designees: dict[int | None, list[tuple[int, LigneCommande, Decimal]]] = {}
    for groupe in groupes:
        designees[groupe.site_id] = []
        sites = list(groupe.sites) or [None] * len(groupe.lues)
        for rang, (demandee, site_demande) in enumerate(
            zip(groupe.lues, sites, strict=True), start=groupe.rang_depart
        ):
            article = articles[demandee.article]  # existe : lu par `lire_lignes`
            par_site = index.get(demandee.article, {})
            try:
                if site_demande is None:
                    site_ligne = designer_ligne_a_livrer(list(par_site), groupe.site_id)
                else:  # la ligne est désignée par son site : jamais deviné, jamais ambigu
                    site_ligne = designer_ligne(list(par_site), site_demande)
            except RefusMetier as erreur:
                message = RefusMetier(f"{article} : {erreur.message}")
                refus.append(_refus_de_ligne(rang, article, groupe.site_id, message))
            else:
                designees[groupe.site_id].append((rang, par_site[site_ligne], demandee.quantite))
    _lever(refus)
    return designees


def retenir_dans_le_reste(
    commande: Commande,
    designees: dict[int | None, list[tuple[int, LigneCommande, Decimal]]],
    controler: Callable[[Decimal, Decimal], None],
    *,
    restes: dict[int, Decimal] | None = None,
) -> dict[int | None, list[tuple[LigneCommande, Decimal]]]:
    """Contrôle chaque quantité d'une livraison contre le reste de sa ligne, lu une seule
    fois sous le verrou : une ligne servie par plusieurs sites (un autre site du
    superutilisateur) est contrôlée sur la somme de ses quantités. Rend {site de départ :
    [(ligne, quantité)]} ; tous les refus réunis, avec leur rang dans le geste et le site de
    leur ligne. `restes` : ceux qu'un remplacement a lus sans ses originaux (M-19)."""
    if restes is None:
        restes = restes_a_livrer(commande)
    pris: dict[int, Decimal] = {}
    refus: list[dict] = []
    retenues: dict[int | None, list[tuple[LigneCommande, Decimal]]] = {}
    for site_depart, lignes in designees.items():
        retenues[site_depart] = []
        for rang, ligne, quantite in lignes:
            deja = pris.get(ligne.pk, Decimal(0))
            try:
                controler(restes[ligne.pk] - deja, quantite)
            except RefusMetier as erreur:
                message = RefusMetier(f"{ligne.article} : {erreur.message}")
                refus.append(_refus_de_ligne(rang, ligne.article, ligne.site_id, message))
            else:
                pris[ligne.pk] = deja + quantite
                retenues[site_depart].append((ligne, quantite))
    _lever(refus)
    return retenues


def figer_et_solder(
    commande: Commande,
    *,
    maintenant: datetime | None = None,
    recalculer_la_date: bool = False,
) -> None:
    """Après un geste sur une commande verrouillée (`verrouiller_commande`) : un seul UPDATE.

    - `figee_le` posée si elle est nulle (première livraison ou annulation, ADR 0008),
      à l'heure du serveur (T101) ;
    - `soldee_le` posée si tout reste est nul (`restes_a_livrer`, geste qu'on vient
      d'écrire compris), à la date réelle la plus tardive des livraisons et des
      annulations vivantes de la commande (T101, T107 : avec l'antidatage, le dernier saisi
      n'est pas forcément le plus tardif ; les retours n'y entrent pas, T117) ;
    - `soldee_le` remise à nulle si un reste redevient positif : une reprise pour erreur
      rouvre la commande (B12, H42, T33 ; permis par le déclencheur « commande figée ») ;
    - `recalculer_la_date` (annuler et remplacer, M-19) : une commande déjà soldée dont tout
      reste est encore nul reprend la date de ses documents vivants, le corrigé pouvant
      porter une autre date que l'original (T621).
    """
    champs = []
    if commande.figee_le is None:
        commande.figee_le = maintenant or timezone.now()
        champs.append("figee_le")
    restes = restes_a_livrer(commande)
    tout_est_nul = not any(restes.values())
    if commande.soldee_le is not None and not tout_est_nul:
        commande.soldee_le = None
        champs.append("soldee_le")
    elif tout_est_nul and (commande.soldee_le is None or recalculer_la_date):
        dates = [
            modele.objects.filter(
                commande=commande, operation__remplacee_par__isnull=True
            ).aggregate(date=Max("operation__date_reelle"))["date"]
            for modele in (Livraison, Annulation)
        ]
        dates = [date for date in dates if date is not None]
        if dates and max(dates) != commande.soldee_le:
            commande.soldee_le = max(dates)
            champs.append("soldee_le")
    if champs:
        commande.save(update_fields=champs)


def sommes_retournees(
    livraison: Livraison | int, *, sauf: Iterable[int] = ()
) -> dict[int, Decimal]:
    """Retourné de chaque ligne de la livraison, causes `client` et `erreur_saisie`
    confondues, par id de ligne de livraison (zéro si rien) ; juste sous le verrou de la
    commande de la livraison (ADR 0008, B10), comme `sommes_livrees`. Retours vivants
    seulement ; `sauf` : le retour qu'un remplacement écarte (M-19)."""
    livraison_id = livraison.pk if isinstance(livraison, Livraison) else livraison
    lignes = LigneLivraison.objects.filter(livraison_id=livraison_id).annotate(
        total=_somme_par_ligne(LigneRetour, "ligne_livraison", via="retour", sauf=sauf)
    )
    return {ligne.pk: ligne.total for ligne in lignes}


def lignes_dans_la_livraison(
    livraison: Livraison, lues: list, *, sauf: Iterable[int] = ()
) -> list[tuple[LigneLivraison, Decimal]]:
    """Pour un retour, commande de la livraison verrouillée (M-9, T120) : chaque ligne
    demandée (`stock.services.Ligne`, lue par `lire_lignes` ; l'article désigne la ligne
    de livraison, unique par livraison : un seul site, ADR 0022) devient (ligne de
    livraison, quantité) ; tous les refus réunis à la forme de T74 : article hors de la
    livraison, article archivé (il ne reçoit plus de mouvement, T56 ; refus lisible avant le
    service), quantité au-delà du livré moins le déjà retourné, causes confondues
    (`controler_retour`, H13), lu sous le verrou par `sommes_retournees`."""
    par_article = {
        ligne.ligne_commande.article_id: ligne
        for ligne in livraison.lignes.select_related("ligne_commande")
    }
    articles = Article.objects.in_bulk({demandee.article for demandee in lues})
    retournes = sommes_retournees(livraison, sauf=sauf)
    site_id = livraison.operation.site_id
    refus: list[dict] = []
    retenues = []
    for rang, demandee in enumerate(lues, start=1):
        article = articles[demandee.article]  # existe : lu par `lire_lignes`
        ligne = par_article.get(demandee.article)
        try:
            if ligne is None:
                raise RefusMetier("cet article n'est pas dans la livraison.")
            controler_utilisable(article.archive, str(article))
            controler_retour(ligne.quantite, retournes[ligne.pk], demandee.quantite)
        except RefusMetier as erreur:
            message = RefusMetier(f"{article} : {erreur.message}")
            refus.append(_refus_de_ligne(rang, article, site_id, message))
        else:
            retenues.append((ligne, demandee.quantite))
    _lever(refus)
    return retenues
