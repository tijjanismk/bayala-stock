"""Gestes de chaque nature, passés par les vrais services, pour les tests des rapports des
mouvements (A-25 à A-27). Toutes les dates sont en septembre 2026, à Bamako ; `maintenant`
suit la date réelle, comme `generer_volume`, pour que l'antidatage ne refuse rien."""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal as D
from io import BytesIO

from django.test import Client as Navigateur
from openpyxl import load_workbook

from commandes.livraisons import livrer
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from metier.dates import FUSEAU
from rapports import export
from stock.corrections import corriger_stock
from stock.deplacements import preparer_deplacement, valider_deplacement
from stock.entrees import saisir_entree
from stock.remplacement import remplacer_document
from stock.stock_initial import importer_stock_initial


def a(jour, heure=10, minute=0):
    return datetime(2026, 9, jour, heure, minute, tzinfo=FUSEAU)


def _apres(moment):
    return moment + timedelta(minutes=1)


def _lignes(lignes):
    return [(article.pk, q) for article, q in lignes]


def stock_initial(qui, site, moment, *lignes):
    return importer_stock_initial(
        qui,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=_lignes(lignes),
        nom_fichier=f"stock-{site.code}.xlsx",
        empreinte=uuid.uuid4().hex * 2,
        maintenant=_apres(moment),
    ).operation


def entree(qui, site, moment, *lignes, reference=""):
    return saisir_entree(
        qui,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=_lignes(lignes),
        reference=reference,
        maintenant=_apres(moment),
    ).operation


def correction(qui, site, moment, *lignes, motif="Casse au déchargement"):
    return corriger_stock(
        qui,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=_lignes(lignes),
        motif=motif,
        maintenant=_apres(moment),
    ).operation


def commande(qui, client, magasin, moment, *lignes):
    return creer_commande(
        qui,
        client=client,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=article.pk, quantite=D(q), site=site.pk)
            for article, q, site in lignes
        ],
        maintenant=_apres(moment),
    ).commande


def livraison(qui, cmd, site, moment, *lignes):
    return livrer(
        qui,
        cmd.pk,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=_lignes(lignes),
        maintenant=_apres(moment),
    ).livraison


def retour(qui, livree, site, moment, *lignes, motif="Sac déchiré"):
    return recevoir_retour(
        qui,
        livree,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause="client",
        motif=motif,
        lignes=_lignes(lignes),
        maintenant=_apres(moment),
    ).retour


def deplacement(qui, origine, destination, moment, *lignes):
    """Prépare puis valide : l'envoi et sa réception entière, au même instant (ADR 0024)."""
    brouillon = preparer_deplacement(
        qui,
        origine=origine.pk,
        destination=destination.pk,
        lignes=_lignes(lignes),
        cle=uuid.uuid4(),
    ).deplacement
    return valider_deplacement(
        qui, brouillon.pk, cle=uuid.uuid4(), date_reelle=moment, maintenant=_apres(moment)
    ).deplacement


def remplacer(qui, original, *lignes, motif="Quantité mal saisie"):
    return remplacer_document(
        qui, original=original, cle=uuid.uuid4(), motif=motif, lignes=_lignes(lignes)
    )


# Lecture des routes


def lire(utilisateur, chemin):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur.get(f"/api{chemin}")


def json_de(utilisateur, chemin):
    reponse = lire(utilisateur, chemin)
    assert reponse.status_code == 200, reponse.content
    return reponse.json()


def feuille_de(utilisateur, chemin):
    reponse = lire(utilisateur, chemin)
    assert reponse.status_code == 200, reponse.content
    assert reponse["Content-Type"] == export.TYPE_XLSX
    return load_workbook(BytesIO(reponse.content)).active


def toutes_les_pages(utilisateur, chemin, par_page=2):
    elements, page = [], 1
    while True:
        corps = json_de(utilisateur, f"{chemin}&page={page}&par_page={par_page}")
        elements += corps["elements"]
        if page * par_page >= corps["total"]:
            return elements, corps
        page += 1
