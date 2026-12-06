"""I-5 : jeux d'essai sur le métier du grossiste, quincaillerie et fers de construction.

Les classeurs versés dans `tests/essai/` sont la référence : `test_jeux_essai.py` les lit
tels quels et les fait passer par l'aperçu et l'import d'I-1, I-2 et I-3. Ce module tient
les mêmes données en Python et sait refaire les classeurs ; le test vérifie que les deux
disent la même chose. Pour refaire les classeurs après un changement des données :

    backend> uv run python tests/jeux_essai.py

Forme des classeurs : celle des gabarits d'import (première feuille, en-têtes en ligne 1).
Tous les articles se comptent en « pièce », la seule unité d'une base neuve avec
« carton » (ADR 0017) ; les barres coupées en deux s'écrivent 0,5 (H15 : deux décimales
au plus). Les codes des articles sont écrits dans le fichier, pour que le stock initial
puisse les citer. Les sites ne s'importent pas : `SITES` dit ceux que le test crée, et
chaque site a son propre fichier de stock (un même fichier est refusé pour deux sites,
H61). Clients fictifs : noms inventés, numéros en 70 00 00 xx.
"""

from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

DOSSIER = Path(__file__).resolve().parent / "essai"
UNITE = "pièce"

# Articles : (code, nom). Barres de 12 m pour le fer à béton, l'UPN et la cornière, de 6 m
# pour les tubes, le double Z et le fer plat.
ARTICLES: list[tuple[str, str]] = [
    ("FAB-6", "Fer à béton HA 6 mm, barre de 12 m"),
    ("FAB-8", "Fer à béton HA 8 mm, barre de 12 m"),
    ("FAB-10", "Fer à béton HA 10 mm, barre de 12 m"),
    ("FAB-12", "Fer à béton HA 12 mm, barre de 12 m"),
    ("FAB-14", "Fer à béton HA 14 mm, barre de 12 m"),
    ("FAB-16", "Fer à béton HA 16 mm, barre de 12 m"),
    ("FAB-20", "Fer à béton HA 20 mm, barre de 12 m"),
    ("TB-20x20", "Tube carré 20 x 20 x 1,2 mm, 6 m"),
    ("TB-25x25", "Tube carré 25 x 25 x 1,2 mm, 6 m"),
    ("TB-30x30", "Tube carré 30 x 30 x 1,5 mm, 6 m"),
    ("TB-40x40", "Tube carré 40 x 40 x 1,5 mm, 6 m"),
    ("TB-50x50", "Tube carré 50 x 50 x 2 mm, 6 m"),
    ("TB-60x60", "Tube carré 60 x 60 x 2 mm, 6 m"),
    ("TB-80x80", "Tube carré 80 x 80 x 3 mm, 6 m"),
    ("TRC-40x20", "Tube rectangulaire 40 x 20 x 1,5 mm, 6 m"),
    ("TRC-60x30", "Tube rectangulaire 60 x 30 x 1,5 mm, 6 m"),
    ("TRC-80x40", "Tube rectangulaire 80 x 40 x 2 mm, 6 m"),
    ("TR-20", "Tube rond 20 mm, 6 m"),
    ("TR-26", "Tube rond 26 mm, 6 m"),
    ("TR-33", "Tube rond 33 mm, 6 m"),
    ("TR-40", "Tube rond 40 mm, 6 m"),
    ("TR-50", "Tube rond 50 mm, 6 m"),
    ("DZ-100", "Double Z 100, 6 m"),
    ("DZ-120", "Double Z 120, 6 m"),
    ("DZ-140", "Double Z 140, 6 m"),
    ("DZ-160", "Double Z 160, 6 m"),
    ("UPN-80", "Profilé UPN 80, barre de 12 m"),
    ("UPN-100", "Profilé UPN 100, barre de 12 m"),
    ("UPN-120", "Profilé UPN 120, barre de 12 m"),
    ("UPN-140", "Profilé UPN 140, barre de 12 m"),
    ("UPN-160", "Profilé UPN 160, barre de 12 m"),
    ("COR-30", "Cornière 30 x 30 x 3 mm, barre de 12 m"),
    ("COR-40", "Cornière 40 x 40 x 4 mm, barre de 12 m"),
    ("COR-50", "Cornière 50 x 50 x 5 mm, barre de 12 m"),
    ("FP-30x3", "Fer plat 30 x 3 mm, 6 m"),
    ("FP-40x4", "Fer plat 40 x 4 mm, 6 m"),
    ("TOL-030", "Tôle ondulée galvanisée 0,30 mm, 2 m"),
    ("TOL-040", "Tôle ondulée galvanisée 0,40 mm, 2 m"),
    ("TOLP-10", "Tôle plane noire 1 mm, 2 x 1 m"),
    ("FIL-RECUIT", "Fil d'attache recuit, rouleau de 25 kg"),
    ("PTE-70", "Pointes 70 mm, paquet de 5 kg"),
    ("PTE-100", "Pointes 100 mm, paquet de 5 kg"),
    ("BAG-25", "Baguettes de soudure 2,5 mm, paquet de 5 kg"),
    ("DISQ-230", "Disque à tronçonner 230 mm"),
    ("CHARN-100", "Charnière à souder 100 mm"),
]

# Clients : (nom, téléphone, quartier) ; tous fictifs. Un client sans téléphone et un sans
# quartier : les deux colonnes sont facultatives (H27).
CLIENTS: list[tuple[str, str, str]] = [
    ("Ets Kanté Bâtiment", "70 00 00 01", "Badalabougou"),
    ("Quincaillerie du Fleuve", "70 00 00 02", "Hamdallaye"),
    ("Soudure Moderne Sangaré", "70 00 00 03", "Lafiabougou"),
    ("Ets Dembélé et Fils", "70 00 00 04", "Djicoroni Para"),
    ("Atelier Métal Kalaban", "70 00 00 05", "Kalaban Coura"),
    ("Moussa Konaté", "70 00 00 06", "Sogoniko"),
    ("Aminata Diallo", "70 00 00 07", "Niamakoro"),
    ("Ets Bah Matériaux", "70 00 00 08", "Magnambougou"),
    ("Menuiserie Métallique Tounkara", "70 00 00 09", "Banconi"),
    ("Chantier Sébénikoro", "70 00 00 10", "Sébénikoro"),
    ("Ets Coulibaly Fer", "70 00 00 11", "Missira"),
    ("Quincaillerie de la Médina", "70 00 00 12", "Médina Coura"),
    ("Seydou Keïta", "70 00 00 13", "Faladié"),
    ("Ferronnerie Baco", "70 00 00 14", "Baco Djicoroni"),
    ("Ets Samaké Construction", "70 00 00 15", "Torokorobougou"),
    ("Mariam Traoré", "70 00 00 16", "Yirimadio"),
    ("Atelier de Sotuba", "70 00 00 17", "Sotuba"),
    ("Ets Fofana Quincaillerie", "70 00 00 18", "Korofina"),
    ("Boubacar Cissé", "", "Boulkassoumbougou"),
    ("Ets Doumbia Toiture", "70 00 00 20", ""),
]

# Sites que le test crée : (clé, nom, nature, clé du magasin). La clé nomme le fichier de
# stock (`stock-<clé>.xlsx`). Le Grand Marché a deux entrepôts, Kalaban Coura un.
SITES: list[tuple[str, str, str, str | None]] = [
    ("grand-marche", "Magasin du Grand Marché", "magasin", None),
    ("sogoniko", "Entrepôt de Sogoniko", "depot", "grand-marche"),
    ("niamakoro", "Entrepôt de Niamakoro", "depot", "grand-marche"),
    ("kalaban", "Magasin de Kalaban Coura", "magasin", None),
    ("kalaban-entrepot", "Entrepôt de Kalaban Coura", "depot", "kalaban"),
]

# Familles : préfixe du code -> (stock type d'un entrepôt, barre qui se coupe en deux).
FAMILLES: dict[str, tuple[int, bool]] = {
    "FAB": (400, True),
    "TB": (150, True),
    "TRC": (90, True),
    "TR": (120, True),
    "DZ": (80, True),
    "UPN": (40, True),
    "COR": (100, True),
    "FP": (60, True),
    "TOL": (500, False),
    "TOLP": (60, False),
    "FIL": (30, False),
    "PTE": (40, False),
    "BAG": (25, False),
    "DISQ": (100, False),
    "CHARN": (200, False),
}

# Par site : part du stock type, et familles tenues (None : toutes).
PROFILS: dict[str, tuple[Decimal, set[str] | None]] = {
    "grand-marche": (Decimal("0.12"), None),
    "sogoniko": (Decimal("1"), None),
    "niamakoro": (Decimal("0.6"), {"FAB", "DZ", "UPN", "COR"}),
    "kalaban": (Decimal("0.08"), None),
    "kalaban-entrepot": (Decimal("0.75"), set(FAMILLES) - {"FIL", "PTE", "BAG", "DISQ", "CHARN"}),
}


def famille(code: str) -> str:
    return code.split("-", 1)[0]


def stock_du_site(cle: str) -> list[tuple[str, Decimal]]:
    """Les lignes `(code, quantité)` du stock initial de `cle`, sans hasard : la quantité
    décroît avec la taille dans une famille ; une barre sur trois a une moitié en plus
    dans les magasins, une sur quatre dans les entrepôts (une barre coupée en deux)."""
    part, tenues = PROFILS[cle]
    magasin = dict((s[0], s[2]) for s in SITES)[cle] == "magasin"
    lignes = []
    rang_dans_la_famille: dict[str, int] = {}
    for numero, (code, _nom) in enumerate(ARTICLES):
        fam = famille(code)
        rang = rang_dans_la_famille.get(fam, 0)
        rang_dans_la_famille[fam] = rang + 1
        if tenues is not None and fam not in tenues:
            continue
        type_, se_coupe = FAMILLES[fam]
        quantite = max(1, int(type_ * part / (1 + Decimal(rang) / 4)))
        if se_coupe and numero % (3 if magasin else 4) == 0:
            quantite = Decimal(quantite) + Decimal("0.5")
        lignes.append((code, Decimal(quantite)))
    return lignes


def classeur(titre: str, en_tetes: list[str], lignes: list[tuple]) -> Workbook:
    livre = Workbook()
    feuille = livre.active
    feuille.title = titre
    feuille.append(en_tetes)
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    feuille.freeze_panes = "A2"
    for ligne in lignes:
        feuille.append(list(ligne))
    return livre


def classeurs() -> dict[str, Workbook]:
    """Nom du fichier -> classeur, dans l'ordre d'import : articles, clients, stocks."""
    resultat = {
        "articles.xlsx": classeur(
            "Articles", ["code", "nom", "unité"], [(c, n, UNITE) for c, n in ARTICLES]
        ),
        "clients.xlsx": classeur(
            "Clients",
            ["nom", "téléphone", "quartier"],
            [tuple(v or None for v in client) for client in CLIENTS],
        ),
    }
    for cle, *_ in SITES:
        resultat[f"stock-{cle}.xlsx"] = classeur(
            "Stock initial", ["code", "quantité"], stock_du_site(cle)
        )
    return resultat


def fabriquer() -> None:
    DOSSIER.mkdir(exist_ok=True)
    for nom, livre in classeurs().items():
        livre.save(DOSSIER / nom)
        print(DOSSIER / nom)


if __name__ == "__main__":
    fabriquer()
