"""Exemples du balayage pour les routes « annuler et remplacer » (A-18, ADR 0020) : chacun
écrit, par les services, le document à remplacer sur `monde.site_interdit` (sur un site neuf
pour le stock initial, qui vient avant tout geste de son site), et rend un appel valide pour
un superutilisateur ; le balayage vérifie qu'un compte à tous les droits reçoit 403.

`tests.balayage` importe ce module : on n'y lit `Appel` qu'à l'appel (import circulaire)."""

import hashlib
import uuid
from datetime import timedelta

from django.utils import timezone

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from comptes.models import Utilisateur
from referentiels.models import Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.stock_initial import importer_stock_initial
from tests import balayage


def _chef() -> Utilisateur:
    return Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}")


def _cle() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _avant(minutes: int):
    return timezone.now() - timedelta(minutes=minutes)


def _corps(m: balayage.Monde, document, quantite: str = "1", **autres) -> dict:
    """Un corps valide ; la date réelle, obligatoire (T923), est celle du document remplacé."""
    operation = getattr(document, "operation", document)
    return {
        "motif": "Balayage",
        "date_reelle": operation.date_reelle.isoformat(),
        "lignes": [{"article": m.article.pk, "quantite": quantite}],
        **autres,
    }


def entree(m: balayage.Monde) -> balayage.Appel:
    faite = saisir_entree(
        _chef(),
        site=m.site_interdit,
        date_reelle=_avant(10),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "1")],
    )
    chemin = f"/stock/entrees/{faite.operation.pk}/remplacement"
    return balayage.Appel(chemin, _corps(m, faite.operation, "2"), _cle())


def correction(m: balayage.Monde) -> balayage.Appel:
    faite = corriger_stock(
        _chef(),
        site=m.site_interdit,
        date_reelle=_avant(10),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "1")],
        motif="Balayage",
    )
    chemin = f"/stock/corrections/{faite.operation.pk}/remplacement"
    return balayage.Appel(chemin, _corps(m, faite.operation, "2"), _cle())


def stock_initial(m: balayage.Monde) -> balayage.Appel:
    code = f"BS{uuid.uuid4().hex[:6]}"
    site = Site.objects.create(code=code, nom=code, nature="magasin")
    empreinte = hashlib.sha256(code.encode()).hexdigest()
    fait = importer_stock_initial(
        _chef(),
        site=site,
        date_reelle=_avant(10),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "5")],
        nom_fichier="balayage.xlsx",
        empreinte=empreinte,
    )
    corps = _corps(m, fait.operation, "6", nom_fichier="balayage.xlsx", empreinte=empreinte)
    return balayage.Appel(f"/stock/stock-initial/{fait.operation.pk}/remplacement", corps, _cle())


def _livraison(m: balayage.Monde):
    chef = _chef()
    commande = creer_commande(
        chef,
        client=m.client,
        magasin=m.site_interdit,
        date_reelle=_avant(30),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=m.article.pk, quantite="2")],
    ).commande
    saisir_entree(
        chef,
        site=m.site_interdit,
        date_reelle=_avant(30),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "2")],
    )
    livree = livrer(
        chef,
        commande,
        site=m.site_interdit,
        date_reelle=_avant(20),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "1")],
    ).livraison
    return chef, commande, livree


def livraison(m: balayage.Monde) -> balayage.Appel:
    _, _, livree = _livraison(m)
    return balayage.Appel(f"/livraisons/{livree.pk}/remplacement", _corps(m, livree, "2"), _cle())


def annulation(m: balayage.Monde) -> balayage.Appel:
    chef, commande, _ = _livraison(m)
    faite = annuler_non_livre(
        chef,
        commande,
        date_reelle=_avant(10),
        cle=uuid.uuid4(),
        cause="client",
        motif="Balayage",
        toute_la_commande=True,
    )
    chemin = f"/annulations/{faite.annulation.pk}/remplacement"
    return balayage.Appel(chemin, _corps(m, faite.annulation, "1"), _cle())


def retour(m: balayage.Monde) -> balayage.Appel:
    chef, _, livree = _livraison(m)
    fait = recevoir_retour(
        chef,
        livree,
        site=m.site_interdit,
        date_reelle=_avant(10),
        cle=uuid.uuid4(),
        cause="client",
        motif="Balayage",
        lignes=[(m.article.pk, "1")],
    )
    return balayage.Appel(
        f"/retours/{fait.retour.pk}/remplacement", _corps(m, fait.retour, "1"), _cle()
    )


EXEMPLES = {
    ("POST", "/stock/entrees/{operation_id}/remplacement"): entree,
    ("POST", "/stock/corrections/{operation_id}/remplacement"): correction,
    ("POST", "/stock/stock-initial/{operation_id}/remplacement"): stock_initial,
    ("POST", "/livraisons/{livraison_id}/remplacement"): livraison,
    ("POST", "/annulations/{annulation_id}/remplacement"): annulation,
    ("POST", "/retours/{retour_id}/remplacement"): retour,
}
