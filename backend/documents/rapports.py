"""Impression d'un rapport à partir de la même sélection que l'export Excel."""

from ninja import Schema

from rapports.export import PAQUET, telecharger

from .pdf import Document, Format
from .tableaux import imprimer_tableau, lignes_bornees

LIBELLES = {
    "site": "Site n°",
    "magasin": "Magasin n°",
    "article": "Article n°",
    "client": "Client n°",
    "auteur": "Auteur n°",
    "nature": "Nature",
    "commande": "Commande",
    "reference": "Référence",
    "apres_coup": "Saisis après coup",
    "etat": "État",
    "cause": "Cause",
    "action": "Action",
    "table": "Table",
    "objet": "Objet",
    "groupe": "Regroupé par",
}


def imprimer_rapport(
    nom,
    titre,
    colonnes,
    lignes,
    sous_totaux=None,
    completer=None,
    *,
    format: Format,
    profil: str,
    filtres: Schema,
    periode_appliquee,
    etat_applique=None,
):
    valeurs = lignes_bornees(lignes)
    if completer:
        valeurs = [
            ligne
            for depart in range(0, len(valeurs), PAQUET)
            for ligne in completer(valeurs[depart : depart + PAQUET])
        ]
    choix = filtres.model_dump(exclude_none=True, exclude_defaults=True)
    if etat_applique is not None:
        choix["etat"] = {"ouvertes": "Ouvertes", "soldees": "Terminées", "toutes": "Toutes"}[
            etat_applique
        ]
    depuis, jusqua = periode_appliquee
    renseignements = [
        ("Du", f"{depuis:%d/%m/%Y}" if depuis else None),
        ("Au", f"{jusqua:%d/%m/%Y}" if jusqua else None),
    ]
    for cle, libelle in LIBELLES.items():
        if cle in choix:
            valeur = choix[cle]
            if isinstance(valeur, bool):
                valeur = "Oui" if valeur else "Non"
            renseignements.append((libelle, valeur))
    if tri := getattr(filtres, "tri", None):
        libelle = next((c.titre for c in colonnes if c.cle == tri), tri)
        sens = {"asc": "croissant", "desc": "décroissant"}.get(getattr(filtres, "sens", None))
        renseignements.append(("Tri demandé", f"{libelle}, {sens}" if sens else libelle))
    return imprimer_tableau(
        nom,
        Document(titre, "", [f"{len(valeurs)} ligne{'s' if len(valeurs) != 1 else ''}"]),
        format,
        colonnes,
        valeurs,
        renseignements=renseignements,
        sous_totaux=sous_totaux,
        profil=profil,
        en_largeur=len(colonnes) > 6,
    )


def exporter_rapport_excel(*arguments, periode_appliquee, etat_applique=None):
    """Le nom du fichier Excel porte déjà sa période et l'état des commandes."""
    return telecharger(*arguments)
