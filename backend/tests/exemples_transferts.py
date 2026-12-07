"""Exemples du balayage pour les routes des transferts, des déplacements et des retours (A-4,
A-23) : chacun crée, par les services, l'envoi, le brouillon, le stock ou la livraison que la
route demande sur
`monde.site_interdit`, pour que le contrôle positif du balayage aboutisse.

`tests.balayage` importe ce module : `Appel` n'y est lu qu'à l'appel, jamais à l'import
(pas d'import circulaire)."""

import uuid

from django.utils import timezone

from commandes.livraisons import livrer
from comptes.models import Utilisateur
from referentiels.models import Site
from stock.deplacements import preparer_deplacement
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


def lire(m):
    # Entre le site interdit et un tiers : qui n'a que le site permis ne le lit pas.
    tiers = Site.objects.create(
        code=f"T{uuid.uuid4().hex[:6]}", nom=f"Tiers {uuid.uuid4().hex[:6]}", nature="magasin"
    )
    return _appel(f"/transferts/{_envoi(m.site_interdit, tiers, m.article)}")


def _brouillon(origine: Site, destination: Site, article) -> int:
    """Un brouillon de déplacement de `origine` vers `destination`, avec du stock à l'origine."""
    _stock(origine, article)
    return preparer_deplacement(
        _chef(),
        origine=origine,
        destination=destination,
        lignes=[(article.pk, "1")],
        cle=uuid.uuid4(),
    ).deplacement.pk


def preparer(m):
    _stock(m.site_interdit, m.article)
    corps = {
        "origine": m.site_interdit.pk,
        "destination": m.site_permis.pk,
        "lignes": [{"article": m.article.pk, "quantite": "1"}],
    }
    return _appel("/deplacements", corps, _cle())


def lire_deplacement(m):
    # Entre le site interdit et un tiers : qui n'a que le site permis ne le lit pas.
    tiers = Site.objects.create(
        code=f"T{uuid.uuid4().hex[:6]}", nom=f"Tiers {uuid.uuid4().hex[:6]}", nature="magasin"
    )
    return _appel(f"/deplacements/{_brouillon(m.site_interdit, tiers, m.article)}")


def modifier(m):
    deplacement = _brouillon(m.site_interdit, m.site_permis, m.article)
    corps = {
        "destination": m.site_permis.pk,
        "lignes": [{"article": m.article.pk, "quantite": "2"}],
    }
    return _appel(f"/deplacements/{deplacement}", corps)


def rejeter(m):
    deplacement = _brouillon(m.site_interdit, m.site_permis, m.article)
    return _appel(f"/deplacements/{deplacement}/rejet", {"motif": "Balayage"})


def valider(m):
    deplacement = _brouillon(m.site_interdit, m.site_permis, m.article)
    return _appel(f"/deplacements/{deplacement}/validation", {}, _cle())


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
    # A-23 (ADR 0024) : déplacements ; l'envoi et la réception directs sont retirés.
    ("GET", "/deplacements"): lambda m: _appel("/deplacements"),
    ("POST", "/deplacements"): preparer,
    ("GET", "/deplacements/{deplacement_id}"): lire_deplacement,
    ("GET", "/deplacements/{deplacement_id}.pdf"): lambda m: _appel(
        f"{lire_deplacement(m).chemin}.pdf?format=a5"
    ),
    ("PATCH", "/deplacements/{deplacement_id}"): modifier,
    ("POST", "/deplacements/{deplacement_id}/rejet"): rejeter,
    ("POST", "/deplacements/{deplacement_id}/validation"): valider,
    ("GET", "/commandes/{commande_id}/livraisons"): livraisons,
    ("POST", "/livraisons/{livraison_id}/retours"): retourner,
}
