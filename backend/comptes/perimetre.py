"""Périmètre d'un utilisateur : les sites où il lit et ceux où il écrit (ADR 0002, 0009, 0032).

Seul endroit qui le dit. Toute route et tout service passent par ici :
- `sites_en_ecriture` : où il agit (sites non archivés) ; les listes de saisie
  ne proposent que ceux-là ;
- `sites_en_lecture` : le magasin courant et ses entrepôts, archives
  comprises. Le superutilisateur peut consulter tous les sites ;
- `exiger_site` : refuse l'écriture sur un site hors de `sites_en_ecriture` ;
  un site archivé que l'auteur lit reçoit un message à part (`SiteArchive`).

- `sites_de_livraison`, `exiger_site_de_livraison` : une livraison et son retour
  se traitent dans le magasin de la commande et ses entrepôts (ADR 0015 et 0016).
"""

from django.contrib.sessions.backends.base import SessionBase
from django.db.models import Q, QuerySet

from referentiels.models import Site

MESSAGE_SITE_NON_AUTORISE = "Ce site ne vous est pas autorisé."
MESSAGE_SITE_ARCHIVE = "Ce site est archivé : il ne reçoit plus d'écriture."
CLE_MAGASIN_COURANT = "magasin_courant"


class SiteNonAutorise(Exception):
    """Écriture demandée sur un site hors du périmètre ; l'API la rend en 403.

    Un seul texte pour un site inconnu, non rattaché ou mal formé (T49) ; un
    site archivé que l'auteur lit lève `SiteArchive` (T130).
    """

    message = MESSAGE_SITE_NON_AUTORISE

    def __init__(self):
        super().__init__(self.message)


class SiteArchive(SiteNonAutorise):
    """Écriture demandée sur un site archivé que l'auteur peut lire (ADR 0010, T130).

    L'auteur voit déjà ce site dans sa lecture : le dire ne révèle rien. Même
    403 que `SiteNonAutorise`, dont elle hérite ; un site hors du périmètre
    garde le message commun (T49).
    """

    message = MESSAGE_SITE_ARCHIVE


class HorsMagasinCourant(SiteNonAutorise):
    message = "Sélectionnez le magasin de cette opération dans l’en-tête."


def sites_autorises(utilisateur) -> QuerySet[Site]:
    """Rattachements et entrepôts associés, avant le choix du magasin de travail."""
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        return Site.objects.none()
    if utilisateur.is_superuser:
        return Site.objects.all()
    rattaches = Site.objects.filter(utilisateurs_autorises__utilisateur=utilisateur)
    return Site.objects.filter(
        Q(pk__in=rattaches.values("pk"))
        | Q(magasin_id__in=rattaches.filter(nature=Site.Nature.MAGASIN).values("pk"))
    )


def sites_en_lecture(utilisateur) -> QuerySet[Site]:
    sites = sites_autorises(utilisateur)
    if not utilisateur.is_superuser and (
        magasin := getattr(utilisateur, "magasin_courant_id", None)
    ):
        return sites.filter(Q(pk=magasin) | Q(magasin_id=magasin))
    return sites


def sites_en_ecriture(utilisateur) -> QuerySet[Site]:
    """Sites où l'utilisateur agit : ceux de la lecture, sans les archivés."""
    return sites_en_lecture(utilisateur).filter(archive=False)


def magasins_de_travail(utilisateur) -> QuerySet[Site]:
    return (
        sites_autorises(utilisateur)
        .filter(nature=Site.Nature.MAGASIN, archive=False)
        .order_by("code")
    )


def charger_magasin_courant(request, *, initialiser=False) -> int | None:
    utilisateur = request.user
    session = getattr(request, "session", None)
    if not isinstance(session, SessionBase):
        return None
    choisi = session.get(CLE_MAGASIN_COURANT)
    if choisi is None and not initialiser:
        return None
    magasins = magasins_de_travail(utilisateur)
    if not isinstance(choisi, int) or not magasins.filter(pk=choisi).exists():
        choisi = magasins.values_list("pk", flat=True).first()
        if choisi is None:
            session.pop(CLE_MAGASIN_COURANT, None)
        else:
            session[CLE_MAGASIN_COURANT] = choisi
    utilisateur.magasin_courant_id = choisi
    return choisi


def sites_du_magasin_courant(utilisateur) -> QuerySet[Site]:
    sites = sites_en_ecriture(utilisateur)
    if magasin := getattr(utilisateur, "magasin_courant_id", None):
        return sites.filter(Q(pk=magasin) | Q(magasin_id=magasin))
    return sites


def exiger_site(utilisateur, site: Site | int, *, appliquer_magasin_courant=True) -> Site:
    """Rend le site si l'utilisateur peut y écrire ; lève `SiteNonAutorise` sinon.

    Un site inconnu ou non rattaché, ou un id mal formé, donne la même erreur
    (T49) : la réponse ne dit pas lequel. Un site archivé que l'utilisateur
    lit lève `SiteArchive` (T130).
    """
    site_id = site.pk if isinstance(site, Site) else site
    try:
        trouve = sites_autorises(utilisateur).filter(pk=site_id).first()
    except TypeError, ValueError:  # id qui n'est pas un entier : « abc », None…
        raise SiteNonAutorise() from None
    if trouve is None:
        raise SiteNonAutorise()
    if trouve.archive:
        raise SiteArchive()
    courant = getattr(utilisateur, "magasin_courant_id", None)
    if (
        appliquer_magasin_courant
        and courant is not None
        and courant not in (trouve.pk, trouve.magasin_id)
    ):
        raise HorsMagasinCourant()
    return trouve


def sites_de_livraison(utilisateur, magasin: Site | int) -> QuerySet[Site]:
    """Sites d'une livraison ou d'un retour dans le magasin courant de la commande."""
    magasin_id = magasin.pk if isinstance(magasin, Site) else magasin
    try:
        permis = (
            sites_du_magasin_courant(utilisateur)
            .filter(pk=magasin_id, nature=Site.Nature.MAGASIN)
            .exists()
        )
    except TypeError, ValueError:
        return Site.objects.none()
    if not permis:
        return Site.objects.none()
    return Site.objects.filter(
        Q(pk=magasin_id) | Q(magasin_id=magasin_id, nature=Site.Nature.DEPOT), archive=False
    )


def exiger_site_de_livraison(utilisateur, magasin: Site | int, site: Site | int) -> Site:
    """Rend le site s'il est dans `sites_de_livraison` ; sinon `SiteArchive` pour un dépôt
    archivé de ce magasin (l'auteur le connaît), `SiteNonAutorise` pour tout le reste (T49)."""
    site_id = site.pk if isinstance(site, Site) else site
    if not isinstance(site_id, int) or isinstance(site_id, bool):
        raise SiteNonAutorise()
    trouve = sites_de_livraison(utilisateur, magasin).filter(pk=site_id).first()
    if trouve is not None:
        return trouve
    magasin_id = magasin.pk if isinstance(magasin, Site) else magasin
    if (
        sites_en_ecriture(utilisateur).filter(pk=magasin_id).exists()
        and Site.objects.filter(pk=site_id, magasin_id=magasin_id, archive=True).exists()
    ):
        raise SiteArchive()
    raise SiteNonAutorise()
