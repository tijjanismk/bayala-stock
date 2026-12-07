"""Exemples du balayage pour les routes de l'inventaire (A-24, ADR 0025) : chacun crée, par
les services, l'inventaire que la route demande sur `monde.site_interdit`, pour que le
contrôle positif du balayage aboutisse.

`tests.balayage` importe ce module : `Appel` n'y est lu qu'à l'appel, jamais à l'import."""

import uuid

from comptes.models import Utilisateur
from stock.inventaires import compter_ligne, ouvrir_inventaire


def _appel(*arguments):
    from tests.balayage import Appel

    return Appel(*arguments)


def _cle() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _inventaire(m, *, compte: bool = False) -> int:
    """Un inventaire ouvert sur le site interdit, son article compté si demandé."""
    chef = Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}")
    inventaire = ouvrir_inventaire(chef, site=m.site_interdit, cle=uuid.uuid4()).inventaire
    if compte:
        compter_ligne(chef, inventaire.pk, article=m.article.pk, quantite="1")
    return inventaire.pk


EXEMPLES = {
    ("GET", "/inventaires"): lambda m: _appel("/inventaires"),
    ("POST", "/inventaires"): lambda m: _appel(
        "/inventaires", {"site": m.site_interdit.pk}, _cle()
    ),
    ("GET", "/inventaires/{inventaire_id}"): lambda m: _appel(f"/inventaires/{_inventaire(m)}"),
    ("GET", "/inventaires/{inventaire_id}.pdf"): lambda m: _appel(
        f"/inventaires/{_inventaire(m)}.pdf?format=a5"
    ),
    ("POST", "/inventaires/{inventaire_id}/lignes"): lambda m: _appel(
        f"/inventaires/{_inventaire(m)}/lignes", {"article": m.article.pk, "quantite": "2"}
    ),
    ("POST", "/inventaires/{inventaire_id}/validation"): lambda m: _appel(
        f"/inventaires/{_inventaire(m, compte=True)}/validation", None, _cle()
    ),
    ("POST", "/inventaires/{inventaire_id}/cloture"): lambda m: _appel(
        f"/inventaires/{_inventaire(m)}/cloture"
    ),
}
