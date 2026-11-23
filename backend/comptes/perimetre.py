"""Périmètre d'un utilisateur : les sites où il lit et ceux où il écrit (ADR 0002, 0009).

Seul endroit qui le dit. Toute route et tout service passent par ici :
- `sites_en_ecriture` : où il agit (sites non archivés) ; les listes de saisie
  ne proposent que ceux-là ;
- `sites_en_lecture` : où il lit, sites archivés compris, pour que
  l'historique reste entier (B4) ;
- `exiger_site` : refuse l'écriture sur un site hors de `sites_en_ecriture`.

Le droit `voir_stock_tous_sites` n'élargit pas `sites_en_lecture` : il ne
donne que les quantités, à lire par les requêtes du stock (H46, T48).
"""

from django.db.models import QuerySet

from referentiels.models import Site

MESSAGE_SITE_NON_AUTORISE = "Ce site ne vous est pas autorisé."


class SiteNonAutorise(Exception):
    """Écriture demandée sur un site hors du périmètre ; l'API la rend en 403.

    Un seul texte, quel que soit le motif (T49).
    """

    message = MESSAGE_SITE_NON_AUTORISE

    def __init__(self):
        super().__init__(self.message)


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

    Un site archivé, inconnu ou non rattaché, ou un id mal formé, donne la
    même erreur (T49) : la réponse ne dit pas lequel.
    """
    site_id = site.pk if isinstance(site, Site) else site
    try:
        trouve = sites_en_ecriture(utilisateur).filter(pk=site_id).first()
    except TypeError, ValueError:  # id qui n'est pas un entier : « abc », None…
        raise SiteNonAutorise() from None
    if trouve is None:
        raise SiteNonAutorise()
    return trouve
