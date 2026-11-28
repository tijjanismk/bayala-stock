"""Exemples du balayage pour les routes des transferts et des retours (A-4) : chacun crée,
par les services, l'envoi, le stock ou la livraison que la route demande sur
`monde.site_interdit`, pour que le contrôle positif du balayage aboutisse.

`tests.balayage` importe ce module : `Appel` n'y est lu qu'à l'appel, jamais à l'import
(pas d'import circulaire)."""

import uuid

from django.utils import timezone

from commandes.livraisons import livrer
from comptes.models import Utilisateur
from referentiels.models import Site
from stock.entrees import saisir_entree
from stock.transferts import envoyer_transfert
from tests import exemples_commandes


def _appel(*arguments):
    from tests.balayage import Appel

    return Appel(*arguments)


def _chef() -> Utilisateur:
    return Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}")


def _cle() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _stock(site: Site, article, quantite: str = "2") -> None:
    saisir_entree(
        _chef(),
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def _envoi(origine: Site, destination: Site, article) -> int:
    _stock(origine, article)
    return envoyer_transfert(
        _chef(),
        site=origine,
        site_destination=destination,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, "2")],
    ).operation.pk


def envoyer(m):
    _stock(m.site_interdit, m.article)
    corps = {
        "site": m.site_interdit.pk,
        "site_destination": m.site_permis.pk,
        "lignes": [{"article": m.article.pk, "quantite": "1"}],
    }
    return _appel("/transferts", corps, _cle())


def lire(m):
    # Entre le site interdit et un tiers : qui n'a que le site permis ne le lit pas.
    tiers = Site.objects.create(code=f"T{uuid.uuid4().hex[:6]}", nom="Tiers", nature="magasin")
    return _appel(f"/transferts/{_envoi(m.site_interdit, tiers, m.article)}")


def recevoir(m):
    envoi = _envoi(m.site_permis, m.site_interdit, m.article)
    corps = {
        "site": m.site_interdit.pk,
        "retour_expediteur": False,
        "lignes": [{"article": m.article.pk, "quantite": "2"}],
    }
    return _appel(f"/transferts/{envoi}/reception", corps, _cle())


def livraisons(m):
    return _appel(f"/commandes/{exemples_commandes._commande(m)}/livraisons")


def retourner(m):
    commande = exemples_commandes._commande(m)
    _stock(m.site_interdit, m.article)
    livraison = livrer(
        _chef(),
        commande,
        site=m.site_interdit,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "2")],
    ).livraison
    corps = {
        "site": m.site_interdit.pk,
        "cause": "client",
        "motif": "Balayage",
        "lignes": [{"article": m.article.pk, "quantite": "1"}],
    }
    return _appel(f"/livraisons/{livraison.pk}/retours", corps, _cle())


EXEMPLES = {
    ("GET", "/transferts"): lambda m: _appel("/transferts"),
    ("GET", "/transferts/destinations"): lambda m: _appel("/transferts/destinations"),  # A-12
    ("GET", "/transferts/{transfert_id}"): lire,
    ("POST", "/transferts"): envoyer,
    ("POST", "/transferts/{transfert_id}/reception"): recevoir,
    ("GET", "/commandes/{commande_id}/livraisons"): livraisons,
    ("POST", "/livraisons/{livraison_id}/retours"): retourner,
}
