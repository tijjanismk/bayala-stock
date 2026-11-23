"""Services qui créent et modifient une commande (M-6 ; H6, H36, H51 ; ADR 0007, 0008).

Création (`creer_commande`), dans cet ordre :
1. droit `commandes.saisir_commande` ; clé déjà connue : même auteur, la commande
   est rendue sans rien écrire ; autre auteur, `CleDejaUtilisee` (ADR 0007, T84) ;
2. saisie : magasin dans le périmètre en écriture (`exiger_site`, ADR 0002),
   date réelle (H35 avec les droits `stock.antidater` et `stock.antidater_long`,
   sans B7 : une commande ne bouge pas de stock), au moins une ligne, un article
   une fois, quantités (`metier.commandes`) ;
3. dans une transaction : verrou partagé du client, du magasin, puis des articles
   triés (`FOR SHARE`, T81) : un archivage simultané attend la fin de la création ;
   client archivé, dépôt, articles archivés refusés (ligne par ligne, comme T74) ;
4. insertion de la commande (la base pose `date_saisie`), puis de ses lignes ; ni
   l'une ni les autres ne vont au journal (ADR 0005, T80).

Modification (`ajouter_ligne`, `changer_quantite`, `retirer_ligne`) : droit, puis
`SELECT … FOR UPDATE` de la commande, toujours en premier (ADR 0008, B10), puis le
site de la commande dans le périmètre, puis le refus d'une commande figée (la base
le refuse aussi). Chaque modification va au journal, avec avant et après.

L'auteur du journal est posé pour la transaction (`set_config(..., true)`, T82) :
dans une requête, le middleware l'a déjà posé au même utilisateur et rien ne
change ; hors requête (console, test), le service signe quand même ses écritures.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from audit.middleware import REGLAGE as REGLAGE_AUTEUR
from comptes.perimetre import SiteNonAutorise, exiger_site
from metier.commandes import (
    controler_articles_de_commande,
    controler_magasin,
    controler_retrait_de_ligne,
    exiger_quantite_commandee,
    reste_a_livrer,
)
from metier.dates import controler_date_reelle
from metier.erreurs import RefusMetier
from metier.referentiels import controler_utilisable
from referentiels.models import Article, Client, Site
from stock.services import CleDejaUtilisee

from .models import Commande, LigneCommande

DROIT = "commandes.saisir_commande"
MESSAGE_DROIT = "Saisir ou modifier une commande demande le droit « saisir une commande »."
CONTRAINTE_CLE = "commandes_commande_cle_unique"
REGLAGE_NAISSANTE = "bayala.commande_naissante"  # lu par audit_journaliser() (T80)

__all__ = [
    "CleDejaUtilisee",
    "Creation",
    "LigneDemandee",
    "ajouter_ligne",
    "changer_quantite",
    "commande_deja_enregistree",
    "creer_commande",
    "restes_a_livrer",
    "retirer_ligne",
]


@dataclass(frozen=True)
class LigneDemandee:
    """Une ligne saisie : l'id de l'article et sa quantité, déjà lue en `Decimal`."""

    article: int
    quantite: Decimal


@dataclass(frozen=True)
class Creation:
    """Ce que rend la création : la commande relue en base, et si elle existait déjà."""

    commande: Commande
    deja_enregistree: bool


class _DejaEnregistree(Exception):
    """Sort de la transaction la commande trouvée en cours de route : rien n'est gardé."""

    def __init__(self, creation: Creation):
        super().__init__()
        self.creation = creation


def _exiger_droit(utilisateur) -> None:
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        raise SiteNonAutorise()
    if not utilisateur.has_perm(DROIT):
        raise PermissionDenied(MESSAGE_DROIT)


def _poser_reglage(nom: str, valeur: str) -> None:
    """Réglage de session local à la transaction en cours (défait avec elle)."""
    with connection.cursor() as curseur:
        curseur.execute("SELECT set_config(%s, %s, true)", [nom, valeur])


def commande_deja_enregistree(utilisateur, cle: UUID) -> Creation | None:
    """La commande de cette clé si elle existe, ou `None` ; `CleDejaUtilisee` si elle est
    d'un autre auteur (ADR 0007)."""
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
    maintenant: datetime | None = None,
) -> Creation:
    """Crée la commande et ses lignes, ou lève l'erreur qui dit pourquoi.

    Erreurs : `PermissionDenied` (sans le droit), `SiteNonAutorise` (403),
    `CleDejaUtilisee` (409), `RefusMetier` (saisie refusée ; `details["lignes"]`
    liste les lignes refusées).
    """
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")
    _exiger_droit(utilisateur)

    deja = commande_deja_enregistree(utilisateur, cle)
    if deja is not None:
        return deja

    site = exiger_site(utilisateur, magasin)
    controler_date_reelle(
        date_reelle,
        maintenant or timezone.now(),
        antidater=utilisateur.has_perm("stock.antidater"),
        antidater_long=utilisateur.has_perm("stock.antidater_long"),
    )
    client_id = _identifiant(client.pk if isinstance(client, Client) else client, "Client inconnu.")
    lignes = [
        LigneDemandee(_identifiant(ligne.article, "Article inconnu."), ligne.quantite)
        for ligne in lignes
    ]
    controler_articles_de_commande([ligne.article for ligne in lignes])
    quantites = [exiger_quantite_commandee(ligne.quantite) for ligne in lignes]

    try:
        with transaction.atomic():
            return _creer(utilisateur, client_id, site.pk, date_reelle, cle, lignes, quantites)
    except _DejaEnregistree as trouvee:
        return trouvee.creation


def _creer(
    utilisateur,
    client_id: int,
    site_id: int,
    date_reelle: datetime,
    cle: UUID,
    lignes: list[LigneDemandee],
    quantites: list[Decimal],
) -> Creation:
    client = _verrouiller(Client, {client_id}, "Client inconnu.")[client_id]
    site = _verrouiller(Site, {site_id}, "Site inconnu.")[site_id]
    if site.archive:  # archivé entre le contrôle et le verrou
        raise SiteNonAutorise()
    articles = _verrouiller(Article, {ligne.article for ligne in lignes}, "Article inconnu.")
    controler_utilisable(client.archive, str(client))
    controler_magasin(site.nature == Site.Nature.MAGASIN, str(site))

    refus = []
    for rang, ligne in enumerate(lignes, start=1):
        article = articles[ligne.article]
        try:
            controler_utilisable(article.archive, str(article))
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, article, erreur))
    if refus:
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)

    _poser_reglage(REGLAGE_AUTEUR, str(utilisateur.pk))
    try:
        with transaction.atomic():
            commande = Commande.objects.create(
                client_id=client_id,
                magasin_id=site_id,
                auteur=utilisateur,
                date_reelle=date_reelle,
                cle=cle,
            )
    except IntegrityError as erreur:
        if _contrainte(erreur) != CONTRAINTE_CLE:
            raise
        # Même clé envoyée en même temps : l'index unique a fait attendre ce second
        # envoi, qui relit la commande enregistrée.
        deja = commande_deja_enregistree(utilisateur, cle)
        if deja is None:
            raise
        raise _DejaEnregistree(deja) from None

    LigneCommande.objects.bulk_create(
        LigneCommande(commande=commande, article_id=ligne.article, quantite=quantite)
        for ligne, quantite in zip(lignes, quantites, strict=True)
    )
    # Les lignes suivantes, même dans cette transaction, sont des modifications (T80).
    _poser_reglage(REGLAGE_NAISSANTE, "")
    return Creation(Commande.objects.get(pk=commande.pk), deja_enregistree=False)


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def _identifiant(valeur: object, inconnu: str) -> int:
    """Un id saisi, en entier ; « abc », None, un booléen ou un flottant sont refusés."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, str)):
        raise RefusMetier(inconnu)
    try:
        return int(valeur)
    except ValueError:
        raise RefusMetier(inconnu) from None


def _verrouiller(modele, ids: set[int], inconnu: str) -> dict:
    """Verrou partagé (`FOR SHARE`), trié par id, puis lecture (comme T70)."""
    with connection.cursor() as curseur:
        curseur.execute(
            f"SELECT id FROM {modele._meta.db_table} WHERE id = ANY(%s) ORDER BY id FOR SHARE",
            [sorted(ids)],
        )
        trouves = {ligne[0] for ligne in curseur.fetchall()}
    if trouves != ids:
        raise RefusMetier(inconnu)
    return modele.objects.in_bulk(ids)


def _refus_de_ligne(rang: int, article: Article, erreur: RefusMetier) -> dict:
    return {
        "rang": rang,
        "article_id": article.pk,
        "code": article.code,
        "nom": article.nom,
        "message": erreur.message,
    }


# Modifications (H6) : toujours sous le verrou de la commande (ADR 0008, B10).


def _ouvrir(utilisateur, commande: Commande | int) -> Commande:
    """Verrouille la commande (`FOR UPDATE`), puis juge le site et l'état figé.

    À appeler dans une transaction ouverte, droit déjà jugé.
    """
    commande_id = commande.pk if isinstance(commande, Commande) else commande
    try:
        trouvee = Commande.objects.select_for_update().filter(pk=commande_id).first()
    except TypeError, ValueError:
        trouvee = None
    if trouvee is None:
        raise RefusMetier("Commande inconnue.")
    exiger_site(utilisateur, trouvee.magasin_id)
    if trouvee.figee_le is not None:
        raise RefusMetier(
            f"La {trouvee} est figée : elle ne se modifie plus. "
            "Un besoin en plus passe par une nouvelle commande (H6)."
        )
    _poser_reglage(REGLAGE_AUTEUR, str(utilisateur.pk))
    return trouvee


def _ligne(commande: Commande, article_id: int) -> LigneCommande:
    ligne = (
        LigneCommande.objects.select_related("article")
        .filter(commande=commande, article_id=article_id)
        .first()
    )
    if ligne is None:
        raise RefusMetier("Cet article n'est pas dans la commande.")
    return ligne


def ajouter_ligne(
    utilisateur, commande: Commande | int, *, article: int, quantite: Decimal
) -> LigneCommande:
    """Ajoute un article à une commande non figée ; un article déjà présent est refusé :
    on change la quantité de sa ligne (H36)."""
    _exiger_droit(utilisateur)
    quantite = exiger_quantite_commandee(quantite)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        article_id = _identifiant(article, "Article inconnu.")
        article_obj = _verrouiller(Article, {article_id}, "Article inconnu.")[article_id]
        controler_utilisable(article_obj.archive, str(article_obj))
        if LigneCommande.objects.filter(commande=commande, article=article_obj).exists():
            raise RefusMetier(
                f"« {article_obj} » est déjà dans la commande : "
                "changez la quantité de sa ligne (H36).",
                article_id=article_obj.pk,
            )
        return LigneCommande.objects.create(
            commande=commande, article=article_obj, quantite=quantite
        )


def changer_quantite(
    utilisateur, commande: Commande | int, *, article: int, quantite: Decimal
) -> LigneCommande:
    """Change la quantité d'une ligne ; la même quantité n'écrit rien."""
    _exiger_droit(utilisateur)
    quantite = exiger_quantite_commandee(quantite)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article)
        if ligne.quantite != quantite:
            ligne.quantite = quantite
            ligne.save(update_fields=["quantite"])
        return ligne


def retirer_ligne(utilisateur, commande: Commande | int, *, article: int) -> None:
    """Retire une ligne d'une commande non figée ; jamais la dernière (H51)."""
    _exiger_droit(utilisateur)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article)
        controler_retrait_de_ligne(LigneCommande.objects.filter(commande=commande).count())
        ligne.delete()


def restes_a_livrer(commande: Commande) -> dict[int, Decimal]:
    """Reste à livrer de chaque ligne, par id d'article (B12).

    Sans livraison, annulation ni retour (M-7 à M-9 les ajouteront), il vaut la
    quantité commandée.
    """
    zero = Decimal("0")
    return {
        ligne.article_id: reste_a_livrer(
            commande=ligne.quantite, livre=zero, repris_pour_erreur=zero, annule=zero
        )
        for ligne in commande.lignes.all()
    }
