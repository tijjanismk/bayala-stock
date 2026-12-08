"""Mécanisme commun des rapports (A-5, réutilisé par A-6 et A-7 ; T205).

Un rapport = une requête qui rend des lignes typées (dictionnaires : `Decimal`,
dates munies de leur fuseau, textes, entiers, booléens) et une liste de `Colonne`.
Les deux routes du rapport appellent la même requête :
- l'écran : `GET /rapports/<nom>`, page JSON (`config/pagination.py`) dont chaque
  élément passe par `en_json()` (quantités en chaînes décimales, dates à Bamako) ;
- le fichier : `GET /rapports/<nom>.xlsx`, `telecharger()` sur toutes les lignes.

Le classeur (openpyxl, ADR 0001) : une feuille, en-têtes en français en gras,
première ligne figée, filtre automatique ; quantités en nombres à trois décimales,
dates à l'heure de Bamako, à la seconde, sans fuseau (Excel n'en a pas). Un texte
reste un texte : jamais lu comme une formule (« =… »), caractères de contrôle retirés,
coupé à 32 767 caractères. Aides des routes : `rapports/commun.py`.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from itertools import batched
from typing import Literal

from django.db.models import QuerySet
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from metier.dates import FUSEAU
from metier.erreurs import RefusMetier

TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_CARACTERES = 32_767  # par cellule, au-delà Excel répare le fichier
MAX_LIGNES = 50_000  # plafond d'un export (porteur, 2026-11-26 ; T208)
MESSAGE_TROP_DE_LIGNES = (
    f"L'export dépasse {MAX_LIGNES} lignes : réduisez la période ou ajoutez un filtre."
)

Genre = Literal["texte", "texte_multiligne", "entier", "quantite", "date_heure", "jour", "oui_non"]
FORMATS = {
    "entier": "0",
    "quantite": "0.000",
    "date_heure": "dd/mm/yyyy hh:mm",
    "jour": "dd/mm/yyyy",
}
LARGEURS = {"texte": 24, "entier": 10, "quantite": 14, "date_heure": 17, "jour": 12}
HORS_XML = re.compile("[\ud800-\udfff\ufffe\uffff]")  # laissés par le filtre d'openpyxl
INTERDITS_DANS_UN_TITRE = str.maketrans({c: " " for c in "[]:*?/\\"})


@dataclass(frozen=True)
class Colonne:
    """Une colonne du fichier : la clé de la ligne, l'en-tête, le genre de la valeur."""

    cle: str
    titre: str
    genre: Genre = "texte"
    largeur: int | None = None


def a_bamako(moment: datetime) -> datetime:
    """L'instant à l'heure de Bamako, fuseau gardé (pour le JSON)."""
    return moment.astimezone(FUSEAU)


def en_json(ligne: Mapping, quantites: Iterable[str], dates: Iterable[str]) -> dict:
    """Une ligne de requête prête pour l'écran : quantités en chaînes, dates à Bamako."""
    sortie = dict(ligne)
    for cle in quantites:
        if sortie.get(cle) is not None:
            sortie[cle] = str(sortie[cle])
    for cle in dates:
        if sortie.get(cle) is not None:
            sortie[cle] = a_bamako(sortie[cle])
    return sortie


def texte(valeur) -> str:
    """Sans caractère que XML 1.0 refuse (contrôles, U+FFFE, U+FFFF, moitié isolée d'une
    paire de substitution : le fichier ne se relirait pas), coupé à la limite d'une cellule
    d'Excel (T209)."""
    valeur = ILLEGAL_CHARACTERS_RE.sub("", str(valeur))
    return HORS_XML.sub("", valeur)[:MAX_CARACTERES]


def cellule(feuille, colonne: Colonne, valeur) -> WriteOnlyCell:
    if valeur is None:
        return WriteOnlyCell(feuille, value=None)
    genre = colonne.genre
    if genre == "quantite":
        valeur = Decimal(valeur)
    elif genre == "entier":
        valeur = int(valeur)
    elif genre == "date_heure":
        # Excel n'a ni fuseau ni microseconde exacte (il arrondit à la milliseconde) : à la seconde.
        valeur = a_bamako(valeur).replace(tzinfo=None, microsecond=0)
    elif genre == "jour":
        valeur = valeur if isinstance(valeur, date) else date.fromisoformat(valeur)
    elif genre == "oui_non":
        valeur = "oui" if valeur else "non"
    else:
        valeur = texte(valeur)
    c = WriteOnlyCell(feuille, value=valeur)
    if isinstance(valeur, str):
        c.data_type = "s"  # « =SOMME(…) » saisi en motif reste un texte, jamais une formule
    if genre in FORMATS:
        c.number_format = FORMATS[genre]
    if genre == "texte_multiligne":
        c.alignment = Alignment(horizontal="right", vertical="top", wrap_text=True)
    return c


def _feuille_des_sous_totaux(livre, colonnes: Sequence[Colonne], sous_totaux: Sequence[Mapping]):
    """Seconde feuille d'un export regroupé (A-20, T704) : une ligne par groupe, dans l'ordre
    de l'écran ; la première feuille garde les lignes, donc son filtre automatique."""
    feuille = livre.create_sheet("Sous-totaux")
    avec_commandes = any(t.get("commandes") is not None for t in sous_totaux)
    cles = list(next((t["quantites"] for t in sous_totaux if t.get("quantites")), {}))
    sommes = [
        next((c for c in colonnes if c.cle == cle), Colonne(cle, cle, "quantite")) for cle in cles
    ]
    entetes = [Colonne("libelle", "Groupe", "texte", 40), Colonne("lignes", "Lignes", "entier", 10)]
    if avec_commandes:
        entetes.append(Colonne("commandes", "Commandes", "entier", 12))
    entetes += [Colonne(c.cle, c.titre, "quantite", 16) for c in sommes]
    for rang, colonne in enumerate(entetes, start=1):
        feuille.column_dimensions[get_column_letter(rang)].width = colonne.largeur or 14
    feuille.freeze_panes = "A2"
    gras = Font(bold=True)
    ligne = []
    for colonne in entetes:
        c = WriteOnlyCell(feuille, value=colonne.titre)
        c.font = gras
        ligne.append(c)
    feuille.append(ligne)
    for total in sous_totaux:
        valeurs = {**total, **(total.get("quantites") or {})}
        feuille.append([cellule(feuille, colonne, valeurs.get(colonne.cle)) for colonne in entetes])


PAQUET = 2000  # lignes lues d'un coup


def classeur(
    titre: str,
    colonnes: Sequence[Colonne],
    lignes: Iterable[Mapping],
    sous_totaux: Sequence[Mapping] | None = None,
    completer: Callable[[list[dict]], list[dict]] | None = None,
) -> bytes:
    """Le fichier `.xlsx` des lignes ; refuse au-delà de `MAX_LIGNES` (`RefusMetier`).
    Regroupé, une seconde feuille « Sous-totaux » suit la première (A-20). `completer` : ce que
    l'écran ajoute aux lignes lues (le document d'origine du journal, A-26), appliqué ici par
    paquet, pour que le fichier et l'écran disent la même chose."""
    # Une requête se compte avant d'être lue : rien n'est chargé au-delà du plafond.
    if isinstance(lignes, QuerySet):
        nombre = lignes.count()
    else:
        lignes = list(lignes)
        nombre = len(lignes)
    if nombre > MAX_LIGNES:
        raise RefusMetier(MESSAGE_TROP_DE_LIGNES)
    livre = Workbook(write_only=True)
    feuille = livre.create_sheet(texte(titre).translate(INTERDITS_DANS_UN_TITRE)[:31] or "Rapport")
    for rang, colonne in enumerate(colonnes, start=1):
        largeur = colonne.largeur or LARGEURS.get(colonne.genre, 12)
        feuille.column_dimensions[get_column_letter(rang)].width = largeur
    feuille.freeze_panes = "A2"
    derniere = get_column_letter(len(colonnes))
    feuille.auto_filter.ref = f"A1:{derniere}{nombre + 1}"
    gras = Font(bold=True)
    en_tetes = []
    for colonne in colonnes:
        c = WriteOnlyCell(feuille, value=colonne.titre)
        c.font = gras
        en_tetes.append(c)
    feuille.append(en_tetes)
    lues = lignes.iterator(chunk_size=PAQUET) if isinstance(lignes, QuerySet) else lignes
    for paquet in batched(lues, PAQUET, strict=False):
        paquet = completer(list(paquet)) if completer else paquet
        for ligne in paquet:
            feuille.append(
                [cellule(feuille, colonne, ligne.get(colonne.cle)) for colonne in colonnes]
            )
    if sous_totaux is not None:
        _feuille_des_sous_totaux(livre, colonnes, sous_totaux)
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()


def telecharger(
    nom: str,
    titre: str,
    colonnes: Sequence[Colonne],
    lignes: Iterable[Mapping],
    sous_totaux: Sequence[Mapping] | None = None,
    completer: Callable[[list[dict]], list[dict]] | None = None,
) -> HttpResponse:
    """Réponse 200 qui porte le fichier `<nom>.xlsx` en pièce jointe."""
    contenu = classeur(titre, colonnes, lignes, sous_totaux, completer)
    reponse = HttpResponse(contenu, content_type=TYPE_XLSX)
    reponse["Content-Disposition"] = f'attachment; filename="{nom}.xlsx"'
    return reponse
