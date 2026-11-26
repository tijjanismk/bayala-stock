"""Périmètre d'un utilisateur : les sites où il lit et ceux où il écrit (ADR 0002, 0009).

Seul endroit qui le dit. Toute route et tout service passent par ici :
- `sites_en_ecriture` : où il agit (sites non archivés) ; les listes de saisie
  ne proposent que ceux-là ;
- `sites_en_lecture` : où il lit, sites archivés compris, pour que
  l'historique reste entier (B4) ;
- `exiger_site` : refuse l'écriture sur un site hors de `sites_en_ecriture` ;
  un site archivé que l'auteur lit reçoit un message à part (`SiteArchive`).

Le droit `voir_stock_tous_sites` n'élargit pas `sites_en_lecture` : il ne
donne que les quantités, à lire par les requêtes du stock (H46, T48).
"""

from django.db.models import QuerySet

from referentiels.models import Site

MESSAGE_SITE_NON_AUTORISE = "Ce site ne vous est pas autorisé."
MESSAGE_SITE_ARCHIVE = "Ce site est archivé : il ne reçoit plus d'écriture."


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


def _agit_sur_tous_les_sites(utilisateur) -> bool:
    # Un superutilisateur actif a tous les droits Django, donc celui-ci.
    return utilisateur.has_perm("comptes.acces_tous_sites")


def sites_en_lecture(utilisateur) -> QuerySet[Site]:
    """Sites que l'utilisateur lit : rattachés ou tous, archivés compris."""
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        return Site.objects.none()
    if _agit_sur_tous_les_sites(utilisateur):
        return Site.objects.all()
    return Site.objects.filter(utilisateurs_autorises__utilisateur=utilisateur)


def sites_en_ecriture(utilisateur) -> QuerySet[Site]:
    """Sites où l'utilisateur agit : ceux de la lecture, sans les archivés."""
    return sites_en_lecture(utilisateur).filter(archive=False)


def exiger_site(utilisateur, site: Site | int) -> Site:
    """Rend le site si l'utilisateur peut y écrire ; lève `SiteNonAutorise` sinon.

    Un site inconnu ou non rattaché, ou un id mal formé, donne la même erreur
    (T49) : la réponse ne dit pas lequel. Un site archivé que l'utilisateur
    lit lève `SiteArchive` (T130).
    """
    site_id = site.pk if isinstance(site, Site) else site
    try:
        trouve = sites_en_lecture(utilisateur).filter(pk=site_id).first()
    except TypeError, ValueError:  # id qui n'est pas un entier : « abc », None…
        raise SiteNonAutorise() from None
    if trouve is None:
        raise SiteNonAutorise()
    if trouve.archive:
        raise SiteArchive()
    return trouve
