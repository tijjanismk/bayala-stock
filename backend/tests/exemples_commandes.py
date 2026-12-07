"""Exemples du balayage pour les routes des commandes (A-3) : chacun crée, par les
services, une commande sur `monde.site_interdit`, et le stock qu'une livraison demande,
pour que le contrôle positif du balayage (utilisateur rattaché à ce site) aboutisse.

`tests.balayage` importe ce module : on n'y lit `Appel` qu'à l'appel (import circulaire)."""

import uuid

from django.utils import timezone

from commandes.services import LigneDemandee, creer_commande
from comptes.models import Utilisateur
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from tests import balayage


def _chef() -> Utilisateur:
    return Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}")


def _commande(m: balayage.Monde, *articles: Article) -> int:
    articles = articles or (m.article,)
    creation = creer_commande(
        _chef(),
        client=m.client,
        magasin=m.site_interdit,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite="2") for a in articles],
    )
    return creation.commande.pk


def _cle() -> dict:
    return {"Idempotency-Key": str(uuid.uuid4())}


def creer(m: balayage.Monde) -> balayage.Appel:
    corps = {
        "client": m.client.pk,
        "magasin": m.site_interdit.pk,
        "lignes": [{"article": m.article.pk, "quantite": "1"}],
    }
    return balayage.Appel("/commandes", corps, _cle())


def lire(m: balayage.Monde) -> balayage.Appel:
    return balayage.Appel(f"/commandes/{_commande(m)}")


def ajouter(m: balayage.Monde) -> balayage.Appel:
    autre = Article.objects.create(code=f"BAL{uuid.uuid4().hex[:6]}", nom="Ajout du balayage")
    corps = {"article": autre.pk, "quantite": "1"}
    return balayage.Appel(f"/commandes/{_commande(m)}/lignes", corps)


def changer(m: balayage.Monde) -> balayage.Appel:
    return balayage.Appel(f"/commandes/{_commande(m)}/lignes/{m.article.pk}", {"quantite": "3"})


def changer_la_reference(m: balayage.Monde) -> balayage.Appel:  # A-17
    return balayage.Appel(f"/commandes/{_commande(m)}", {"reference": "FAC-1"})


def changer_le_site(m: balayage.Monde) -> balayage.Appel:  # A-19 : « vers » le même site
    corps = {"vers": m.site_interdit.pk}
    return balayage.Appel(f"/commandes/{_commande(m)}/lignes/{m.article.pk}/site", corps)


def retirer(m: balayage.Monde) -> balayage.Appel:
    autre = Article.objects.create(code=f"BAL{uuid.uuid4().hex[:6]}", nom="Retrait du balayage")
    return balayage.Appel(
        f"/commandes/{_commande(m, m.article, autre)}/lignes/{autre.pk}/retrait", {}
    )


def livrer(m: balayage.Monde) -> balayage.Appel:
    commande = _commande(m)
    saisir_entree(
        _chef(),
        site=m.site_interdit,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(m.article.pk, "2")],
    )
    corps = {"site": m.site_interdit.pk, "lignes": [{"article": m.article.pk, "quantite": "2"}]}
    return balayage.Appel(f"/commandes/{commande}/livraisons", corps, _cle())


def livrer_sites(m: balayage.Monde) -> balayage.Appel:
    """A-13 : le magasin interdit et un de ses dépôts ; le compte du contrôle positif,
    rattaché au seul magasin, livre aussi depuis le dépôt (ADR 0015). Chaque ligne se livre
    depuis son site : la commande en a une au magasin et une au dépôt (ADR 0022)."""
    code = f"BD{uuid.uuid4().hex[:6]}"
    depot = Site.objects.create(code=code, nom=code, nature="depot", magasin=m.site_interdit)
    commande = creer_commande(
        _chef(),
        client=m.client,
        magasin=m.site_interdit,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=m.article.pk, quantite="1", site=site.pk)
            for site in (m.site_interdit, depot)
        ],
    ).commande.pk
    for site in (m.site_interdit, depot):
        saisir_entree(
            _chef(),
            site=site,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[(m.article.pk, "1")],
        )
    corps = {
        "envois": [
            {"site": site.pk, "lignes": [{"article": m.article.pk, "quantite": "1"}]}
            for site in (m.site_interdit, depot)
        ]
    }
    return balayage.Appel(f"/commandes/{commande}/livraisons/sites", corps, _cle())


def annuler(m: balayage.Monde) -> balayage.Appel:
    corps = {"cause": "client", "motif": "Balayage", "toute_la_commande": True}
    return balayage.Appel(f"/commandes/{_commande(m)}/annulations", corps, _cle())


EXEMPLES = {
    ("POST", "/commandes"): creer,
    ("GET", "/commandes"): lambda m: balayage.Appel("/commandes"),
    ("GET", "/commandes/{commande_id}"): lire,
    ("GET", "/commandes/{commande_id}.pdf"): lambda m: balayage.Appel(
        f"/commandes/{_commande(m)}.pdf?format=a5"
    ),
    ("PATCH", "/commandes/{commande_id}"): changer_la_reference,  # A-17
    ("POST", "/commandes/{commande_id}/lignes"): ajouter,
    ("PATCH", "/commandes/{commande_id}/lignes/{article_id}"): changer,
    ("POST", "/commandes/{commande_id}/lignes/{article_id}/site"): changer_le_site,  # A-19
    ("POST", "/commandes/{commande_id}/lignes/{article_id}/retrait"): retirer,
    ("POST", "/commandes/{commande_id}/livraisons"): livrer,
    ("POST", "/commandes/{commande_id}/annulations"): annuler,
    ("GET", "/commandes/{commande_id}/annulations"): lambda m: balayage.Appel(  # A-28
        f"/commandes/{_commande(m)}/annulations"
    ),
    ("POST", "/commandes/{commande_id}/livraisons/sites"): livrer_sites,  # A-13
    ("GET", "/magasins/{magasin_id}/emplacements"): lambda m: balayage.Appel(
        f"/magasins/{m.site_interdit.pk}/emplacements?article={m.article.pk}"
    ),  # A-13
}
