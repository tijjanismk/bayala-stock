"""Mécanisme commun des imports Excel (I-1 ; réutilisé par I-2 et I-3).

1. `recevoir(fichier)` : le fichier envoyé, borné en taille, avec son empreinte SHA-256.
2. `lire_feuille(recu)` : la première feuille du classeur ; un fichier qui n'est pas
   un `.xlsx` lisible est refusé avec un message, jugé sur son contenu, pas sur son nom.
3. `lire_lignes(feuille, colonnes)` : l'en-tête (ligne 1) est lu sans casse ni accent ;
   une colonne obligatoire absente est refusée, une colonne inconnue est signalée
   (`Lecture.colonnes_ignorees`), jamais lue. Puis toutes les lignes de données, dans
   l'ordre, vides comprises, chacune avec son numéro Excel (consigne I-3) ; une case vide
   ou blanche vaut `None`, un texte est nettoyé de ses espaces, un nombre reste un nombre.
4. `en_texte(valeur)` : une case lue en texte (« 1234 » pour 1234 ou 1234,0).
5. `refuser_les_erreurs(erreurs)` : `RefusMetier` dont `lignes` donne ligne, colonne
   (lettre Excel), champ et message de chaque erreur.
Rien n'est écrit ici ; la conservation du fichier est dans `imports/conservation.py`.
"""

import hashlib
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from metier.erreurs import RefusMetier

TAILLE_MAX = 5 * 1024 * 1024  # un fichier de 5 000 articles pèse moins de 300 Ko
MAX_LIGNES = 20_000  # lignes de données non vides
MESSAGE_PAS_XLSX = (
    "Ce fichier n'est pas un classeur Excel (.xlsx) : dans Excel, « Enregistrer sous », "
    "type « Classeur Excel (*.xlsx) », puis recommencez."
)
MESSAGE_TROP_GROS = f"Le fichier dépasse {TAILLE_MAX // (1024 * 1024)} Mo."
MESSAGE_TROP_DE_LIGNES = f"Le fichier dépasse {MAX_LIGNES} lignes."
MESSAGE_SANS_LIGNE = "Le fichier ne contient aucune ligne sous l'en-tête."
MESSAGE_ERREURS = "Le fichier contient des erreurs : rien n'est importé."


@dataclass(frozen=True)
class FichierRecu:
    nom: str
    contenu: bytes
    empreinte: str  # SHA-256, 64 caractères hexadécimaux en minuscules


@dataclass(frozen=True)
class ColonneAttendue:
    champ: str  # nom dans le code : « unite »
    titre: str  # en-tête du gabarit : « unité »
    obligatoire: bool = True


@dataclass(frozen=True)
class LigneLue:
    numero: int  # numéro de la ligne dans Excel
    valeurs: dict[str, object]  # champ → valeur, `None` pour une case vide

    @property
    def vide(self) -> bool:
        return all(v is None for v in self.valeurs.values())


@dataclass
class Lecture:
    lignes: list[LigneLue]
    lettres: dict[str, str]  # champ → lettre de sa colonne dans le fichier
    colonnes_ignorees: list[str] = field(default_factory=list)

    def erreur(self, ligne: int, champ: str, message: str) -> dict:
        return {
            "ligne": ligne,
            "colonne": self.lettres.get(champ, ""),
            "champ": champ,
            "message": message,
        }


def recevoir(fichier) -> FichierRecu:
    """Lit le fichier envoyé (un `UploadedFile`), au plus `TAILLE_MAX` octets."""
    contenu = fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise RefusMetier(MESSAGE_TROP_GROS)
    nom = (fichier.name or "").strip() or "fichier.xlsx"
    return FichierRecu(nom, contenu, hashlib.sha256(contenu).hexdigest())


def lire_feuille(recu: FichierRecu):
    """Première feuille du classeur, en lecture seule, valeurs calculées des formules."""
    try:
        livre = load_workbook(BytesIO(recu.contenu), read_only=True, data_only=True)
        return livre.worksheets[0]
    except Exception as erreur:  # zip, XML, format : openpyxl lève des erreurs de toute sorte
        raise RefusMetier(MESSAGE_PAS_XLSX) from erreur


def cle_d_en_tete(valeur) -> str:
    """« Unité » , « UNITE », « unité  » → « unite »."""
    texte = unicodedata.normalize("NFKD", str(valeur or "")).encode("ascii", "ignore").decode()
    return " ".join(texte.lower().split())


def nettoyer(valeur):
    if isinstance(valeur, str):
        valeur = valeur.strip()
        return valeur or None
    return valeur


def en_texte(valeur) -> str | None:
    """Une case en texte : un code tapé en nombre (1234 ou 1234,0) devient « 1234 »."""
    if valeur is None:
        return None
    if isinstance(valeur, bool):
        return "VRAI" if valeur else "FAUX"
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    return str(valeur).strip() or None


def lire_lignes(feuille, colonnes: Sequence[ColonneAttendue]) -> Lecture:
    """En-tête puis lignes de données ; refuse une colonne obligatoire absente ou en double."""
    rangees = feuille.iter_rows(values_only=True)
    en_tete = next(rangees, None) or ()
    attendues = {cle_d_en_tete(c.titre): c for c in colonnes}
    position: dict[str, int] = {}
    lettres: dict[str, str] = {}
    ignorees, erreurs = [], []
    for rang, titre in enumerate(en_tete):
        cle = cle_d_en_tete(titre)
        if not cle:
            continue
        lettre = get_column_letter(rang + 1)
        colonne = attendues.get(cle)
        if colonne is None:
            ignorees.append(str(titre).strip())
        elif colonne.champ in position:
            erreurs.append(
                {
                    "ligne": 1,
                    "colonne": lettre,
                    "champ": colonne.champ,
                    "message": f"La colonne « {colonne.titre} » figure deux fois.",
                }
            )
        else:
            position[colonne.champ] = rang
            lettres[colonne.champ] = lettre
    for colonne in colonnes:
        if colonne.obligatoire and colonne.champ not in position:
            erreurs.append(
                {
                    "ligne": 1,
                    "colonne": "",
                    "champ": colonne.champ,
                    "message": f"La colonne « {colonne.titre} » manque.",
                }
            )
    refuser_les_erreurs(erreurs)
    lignes, non_vides = [], 0
    for numero, rangee in enumerate(rangees, start=2):
        valeurs = {
            champ: nettoyer(rangee[rang]) if rang < len(rangee) else None
            for champ, rang in position.items()
        }
        ligne = LigneLue(numero, valeurs)
        if not ligne.vide:
            non_vides += 1
            if non_vides > MAX_LIGNES:
                raise RefusMetier(MESSAGE_TROP_DE_LIGNES)
        lignes.append(ligne)
    while lignes and lignes[-1].vide:  # lignes vides du bas de la feuille
        lignes.pop()
    if not lignes:
        raise RefusMetier(MESSAGE_SANS_LIGNE)
    return Lecture(lignes, lettres, ignorees)


def refuser_les_erreurs(erreurs: list[dict]) -> None:
    if erreurs:
        raise RefusMetier(MESSAGE_ERREURS, lignes=erreurs)
