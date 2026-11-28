"""Import des clients (I-2) : même mécanisme que les articles (`imports/articles.py`).

Trois colonnes seulement : nom, téléphone, quartier (H27). Toute autre colonne est
signalée et jamais lue (`Lecture.colonnes_ignorees`) ; le fichier gardé sur le disque
n'est pas celui envoyé mais un classeur refait avec ces trois colonnes, sous l'empreinte
du fichier envoyé (T370) : rien d'autre n'est stocké. Un doublon
(même nom, même téléphone, T27 ; comparaison de T370) est signalé et n'est pas créé.
Refus, dans l'ordre : fichier déjà importé (empreinte, T350), erreurs de lignes, aucun
client à créer. Pas de verrou contre deux validations simultanées : défaut admis, comme
pour la création à la main (T370). Les clients se créent par `bulk_create`, journalisés
ligne à ligne par le déclencheur d'audit (ADR 0005) ; le fichier est gardé ensuite.
"""

import logging
from dataclasses import dataclass
from io import BytesIO

from django.db import transaction
from openpyxl import Workbook
from openpyxl.styles import Font

from imports import conservation
from imports.lecture import (
    ColonneAttendue,
    FichierRecu,
    Lecture,
    en_texte,
    lire_feuille,
    lire_lignes,
    refuser_les_erreurs,
)
from metier.erreurs import RefusMetier
from metier.imports import ExamenClients, cle_de_client, examiner_clients
from referentiels.models import Client, tirer_codes

NATURE = "clients"
COLONNES = (
    ColonneAttendue("nom", "nom"),
    ColonneAttendue("telephone", "téléphone", obligatoire=False),
    ColonneAttendue("quartier", "quartier", obligatoire=False),
)
MESSAGE_RIEN_A_CREER = "Aucun client à créer : tous les clients du fichier sont déjà connus."

journal = logging.getLogger(__name__)


@dataclass
class Examen:
    fichier: FichierRecu
    lecture: Lecture
    resultat: ExamenClients
    deja_importe_le: object  # datetime | None

    def erreurs(self) -> list[dict]:
        return [self.lecture.erreur(e.ligne, e.champ, e.message) for e in self.resultat.erreurs]


def examiner(recu: FichierRecu) -> Examen:
    """Lit et juge le fichier, sans rien écrire."""
    lecture = lire_lignes(lire_feuille(recu), COLONNES)
    lignes = [
        (
            ligne.numero,
            en_texte(ligne.valeurs.get("nom")),
            en_texte(ligne.valeurs.get("telephone")),
            en_texte(ligne.valeurs.get("quartier")),
        )
        for ligne in lecture.lignes
        if not ligne.vide
    ]
    connues = {cle_de_client(n, t) for n, t in Client.objects.values_list("nom", "telephone")}
    return Examen(
        recu,
        lecture,
        examiner_clients(lignes, connues),
        conservation.importe_le(NATURE, recu.empreinte),
    )


@dataclass(frozen=True)
class Resultat:
    crees: int
    doublons: int
    fichier_conserve: bool


def importer(recu: FichierRecu) -> Resultat:
    """Valide l'import : tout ou rien, puis garde le fichier sous son empreinte."""
    examen = examiner(recu)
    if examen.deja_importe_le is not None:
        raise RefusMetier(conservation.message_deja_importe(examen.deja_importe_le))
    refuser_les_erreurs(examen.erreurs())
    a_creer = examen.resultat.a_creer
    if not a_creer:
        raise RefusMetier(MESSAGE_RIEN_A_CREER)
    with transaction.atomic():
        Client.objects.bulk_create(
            Client(code=code, nom=c.nom, telephone=c.telephone, quartier=c.quartier)
            for code, c in zip(
                tirer_codes("referentiels_code_client", len(a_creer)), a_creer, strict=True
            )
        )
    try:
        conservation.conserver(NATURE, recu.empreinte, classeur_conserve(examen.lecture))
        conserve = True
    except OSError:
        journal.exception("Fichier d'import non conservé : %s", recu.empreinte)
        conserve = False
    return Resultat(len(a_creer), len(examen.resultat.doublons), conserve)


def classeur_conserve(lecture: Lecture) -> bytes:
    """Le fichier à garder : les trois colonnes attendues seulement, lignes non vides."""
    livre = Workbook()
    feuille = livre.active
    feuille.title = "Clients"
    feuille.append([c.titre for c in COLONNES])
    for ligne in lecture.lignes:
        if not ligne.vide:
            feuille.append([ligne.valeurs.get(c.champ) for c in COLONNES])
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()


def gabarit() -> bytes:
    """Le classeur à remplir : en-têtes en gras, téléphone au format texte, une feuille d'aide."""
    livre = Workbook()
    feuille = livre.active
    feuille.title = "Clients"
    feuille.append([c.titre for c in COLONNES])
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    feuille.freeze_panes = "A2"
    for lettre, largeur in (("A", 40), ("B", 18), ("C", 24)):
        feuille.column_dimensions[lettre].width = largeur
    feuille.column_dimensions["B"].number_format = "@"  # « 00223… » garde ses zéros
    aide = livre.create_sheet("Aide")
    for ligne in (
        "Une ligne par client, à partir de la ligne 2 de la feuille « Clients ».",
        "nom : obligatoire, 200 caractères au plus.",
        "téléphone : facultatif, 30 caractères au plus.",
        "quartier : facultatif, 100 caractères au plus.",
        "Aucune autre colonne n'est lue : elle est signalée et rien n'en est gardé.",
        "Un client déjà connu (même nom, même téléphone) est signalé et n'est pas créé ;",
        "le nom se compare sans majuscules ni espaces en trop, le téléphone sur ses chiffres.",
    ):
        aide.append([ligne])
    aide.column_dimensions["A"].width = 90
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()
