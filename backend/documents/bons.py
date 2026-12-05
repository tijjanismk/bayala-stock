"""Le bon d'une opération (A-33, ADR 0028) : un document mis en forme, en A4 ou en A5.

Il se construit depuis le détail que lit l'écran (`stock.api.detailler`, après
`operation_lisible` : mêmes droits, mêmes sites) et ne calcule rien. Chaque nature a son bon
(porteur, 2026-12-05) : titre, mots de la colonne des quantités et signatures dans `BONS`.
- Livraison, retour, entrée et stock initial vont dans un seul sens : la quantité s'écrit
  sans signe, sous un titre qui dit le sens (« Quantité livrée »).
- Les autres natures gardent les mots de l'écran : « entre 5 », « sort 3 ».
- Une annulation n'écrit aucun mouvement (ADR 0003) : son bon le dit, en mots.
- Un document remplacé le dit sous l'en-tête (ADR 0020) : un bon remplacé ne trompe pas.
Du client, le nom et le quartier, jamais le téléphone (T215) ; aucun prix (H3).
"""

from dataclasses import dataclass
from datetime import datetime

from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Flowable, KeepTogether, Paragraph, Spacer, Table, TableStyle

from .ecriture import date_longue, mouvement_lisible, sans_signe, texte
from .pdf import (
    FILET,
    FOND_DES_EN_TETES,
    POLICE,
    POLICE_GRASSE,
    Document,
    EnTete,
    Format,
    Mise,
    fabriquer,
)


@dataclass(frozen=True)
class Bon:
    """Ce qui change d'une nature à l'autre."""

    titre: str
    signatures: tuple[str, str]
    colonne: str = "Mouvement"  # titre de la colonne des quantités
    sens_unique: bool = False  # vrai : la quantité s'écrit sans signe


BONS = {
    "livraison": Bon(
        "Bon de livraison", ("Remis par", "Reçu par le client"), "Quantité livrée", True
    ),
    "retour": Bon("Bon de retour", ("Rendu par le client", "Reçu par"), "Quantité rendue", True),
    "entree": Bon("Bon d'entrée", ("Livré par", "Reçu par"), "Quantité reçue", True),
    "stock_initial": Bon(
        "Bon de stock initial", ("Établi par", "Approuvé par"), "Quantité au départ", True
    ),
    "envoi": Bon("Bon d'envoi", ("Envoyé par", "Transporté par")),
    "reception": Bon("Bon de réception", ("Remis par", "Reçu par")),
    "correction": Bon("Bon de correction", ("Établi par", "Approuvé par")),
    "annulation": Bon("Bon d'annulation du non-livré", ("Établi par", "Le client")),
    "contre_passation": Bon("Bon de contre-passation", ("Établi par", "Approuvé par")),
    "inventaire": Bon("Bon des écarts d'inventaire", ("Établi par", "Approuvé par")),
}
SANS_MOUVEMENT = (
    "Une annulation ne déplace aucune marchandise : les quantités annulées sont sur la fiche "
    "de la commande."
)
AUCUN_ARTICLE = "Aucun article."
MENTION_SIGNATURE = "Nom, date et signature"
SANS_EFFET_SUR_LE_STOCK = "ne change pas le stock"  # ligne `en_transit` (E-48)
MARGE_DE_CELLULE = 6  # marge gauche et droite d'une cellule de `Table`, en points (défaut)


def _informations(detail: dict, mise: Mise) -> list[Flowable]:
    """Qui, quand, pourquoi : une ligne par information présente, en paragraphes (un motif
    long passe d'une page à l'autre)."""
    lignes = [
        ("Date du geste", date_longue(detail["date_reelle"])),
        ("Saisi par", detail["auteur"]),
        ("Saisi le", date_longue(detail["date_saisie"])),
    ]
    if detail["commande_numero"]:
        lignes.append(("Commande", detail["commande_numero"]))
    if detail["client_nom"]:
        quartier = detail["client_quartier"]
        lignes.append(
            ("Client", f"{detail['client_nom']}, {quartier}" if quartier else detail["client_nom"])
        )
    if detail["motif"]:
        lignes.append(("Motif", detail["motif"]))
    if detail["reference"]:
        lignes.append(("Référence", detail["reference"]))
    return [Paragraph(f"<b>{nom} :</b> {texte(valeur)}", mise.normal) for nom, valeur in lignes]


def _remplacement(detail: dict, mise: Mise) -> list[Flowable]:
    sortie = []
    if detail.get("remplacee_par_numero"):
        sortie.append(
            Paragraph(
                f"<b>Document remplacé par {texte(detail['remplacee_par_numero'])} : "
                "ce bon n'est plus valable.</b>",
                mise.normal,
            )
        )
    if detail.get("remplace_numero"):
        sortie.append(
            Paragraph(f"<b>Remplace {texte(detail['remplace_numero'])}.</b>", mise.normal)
        )
    if sortie:
        sortie.append(Spacer(1, mise.corps * 0.6))
    return sortie


def _tableau(detail: dict, bon: Bon, mise: Mise, noms_des_sites: dict[int, str]) -> Flowable:
    """Les lignes de l'opération ; la colonne « Site » quand une ligne touche un autre site
    que celui de l'opération, ou une ligne qui ne change pas le stock."""
    lignes = detail["lignes"]
    avec_site = any(lg["site_id"] != detail["site_id"] or lg["en_transit"] for lg in lignes)
    en_tetes = ["Article", "Code", *(["Site"] if avec_site else []), bon.colonne, "Unité"]
    rangs = [
        [
            Paragraph(f"<b>{t}</b>", mise.a_droite if t == bon.colonne else mise.normal)
            for t in en_tetes
        ]
    ]
    quantites = [
        sans_signe(lg["quantite"]) if bon.sens_unique else mouvement_lisible(lg["quantite"])
        for lg in lignes
    ]
    for lg, quantite in zip(lignes, quantites, strict=True):
        rang = [Paragraph(texte(lg["nom"]), mise.normal), Paragraph(texte(lg["code"]), mise.normal)]
        if avec_site:
            # Un site hors du périmètre se dit comme à l'écran (`nomDuSite`, T1211).
            site = noms_des_sites.get(lg["site_id"], f"Site n° {lg['site_id']}")
            # Depuis E-48, aucun texte ne dit « transit » : une ligne que le serveur rend
            # `en_transit` dit « ne change pas le stock », sous le site, comme l'écran (T1201).
            cellule = texte(site) + (f"<br/>{SANS_EFFET_SUR_LE_STOCK}" if lg["en_transit"] else "")
            rang.append(Paragraph(cellule, mise.normal))
        rang += [
            Paragraph(texte(quantite), mise.a_droite),
            Paragraph(texte(lg["unite"]), mise.normal),
        ]
        rangs.append(rang)
    # « Mouvement » et « Quantité livrée » tiennent sur une ligne en A5 (vu à l'œil).
    parts = [0.3, 0.16, 0.24, 0.18, 0.12] if avec_site else [0.46, 0.18, 0.22, 0.14]
    # Quantité, unité, puis code ne se coupent pas, dans cet ordre de priorité (vu à l'œil :
    # « ART-0000 » puis « 2 », « carto » puis « n »).
    entiers = {
        en_tetes.index(bon.colonne): quantites,
        len(en_tetes) - 1: [lg["unite"] for lg in lignes],
        1: [lg["code"] for lg in lignes],
    }
    largeurs = _largeurs(parts, en_tetes, entiers, mise)
    tableau = Table(rangs, colWidths=largeurs, repeatRows=1)
    tableau.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, FILET),
                ("BACKGROUND", (0, 0), (-1, 0), FOND_DES_EN_TETES),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tableau


def _largeur_de(textes: list[str], police: str, mise: Mise) -> float:
    plus_long = max((pdfmetrics.stringWidth(t, police, mise.corps) for t in textes), default=0)
    return plus_long + 2 * MARGE_DE_CELLULE + 1


def _largeurs(
    parts: list[float], en_tetes: list[str], entiers: dict[int, list[str]], mise: Mise
) -> list[float]:
    """Les largeurs des colonnes (T1210). Une colonne de `entiers` (rang : ses textes, par ordre
    de priorité) prend la largeur de son plus long texte, qui ne se coupe donc pas en deux
    lignes lues comme deux valeurs : la quantité jusqu'à son plafond, 999 999 999,999
    (`metier/quantites.py`), l'unité, le code d'article, en A4 comme en A5. Les autres colonnes
    gardent au moins la largeur de leur titre et se partagent le reste dans leurs proportions.
    Quand tout ne tient pas (A5, colonne « Site », code de 30 caractères), la dernière colonne
    entière redevient libre : seul le code peut alors se couper, jamais un nombre."""
    entiers = dict(entiers)
    while True:
        voulues = {
            rang: max(parts[rang] * mise.largeur, _largeur_de(textes, POLICE, mise))
            for rang, textes in entiers.items()
        }
        libres = [i for i in range(len(parts)) if i not in entiers]
        minimums = {i: _largeur_de(en_tetes[i].split(), POLICE_GRASSE, mise) for i in libres}
        reste = mise.largeur - sum(voulues.values()) - sum(minimums.values())
        if reste >= 0 or len(entiers) == 1:
            break
        entiers.popitem()  # la moins prioritaire (le code) redevient libre
    somme = sum(parts[i] for i in libres)
    reste = max(reste, 0)
    return [
        voulues[i] if i in voulues else minimums[i] + reste * parts[i] / somme
        for i in range(len(parts))
    ]


def _signatures(bon: Bon, mise: Mise) -> Flowable:
    """Deux cadres vides, chacun avec son mot ; aucune case ni coche (ADR 0021)."""
    hauteur = 22 * mm if mise.format == "a4" else 16 * mm
    cadres = [
        [
            Paragraph(f"<b>{texte(mot)}</b>", mise.normal),
            Paragraph(MENTION_SIGNATURE, mise.petit),
            Spacer(1, hauteur),
        ]
        for mot in bon.signatures
    ]
    ecart = 6 * mm
    largeur = (mise.largeur - ecart) / 2
    tableau = Table([[cadres[0], "", cadres[1]]], colWidths=[largeur, ecart, largeur])
    tableau.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (0, 0), 0.8, FILET),
                ("BOX", (2, 0), (2, 0), 0.8, FILET),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return KeepTogether([Spacer(1, mise.corps * 1.5), tableau])


def bon_d_operation(
    detail: dict,
    format: Format,
    *,
    imprime_le: datetime,
    noms_des_sites: dict[int, str] | None = None,
    entete: EnTete | None = None,
) -> bytes:
    """Le PDF du bon de l'opération décrite par `detail` (la sortie de `detailler`).
    `noms_des_sites` : « nom (code) » des autres sites des lignes que l'utilisateur lit ; un site
    absent se dit « Site n° 3 », comme à l'écran (T1211)."""
    bon = BONS[detail["nature"]]
    noms = {
        detail["site_id"]: f"{detail['site_nom']} ({detail['site_code']})",
        **(noms_des_sites or {}),
    }
    document = Document(
        titre=bon.titre,
        numero=detail["numero"],
        details=[noms[detail["site_id"]], date_longue(detail["date_reelle"])],
    )

    def contenu(mise: Mise) -> list[Flowable]:
        blocs = [*_remplacement(detail, mise), *_informations(detail, mise)]
        blocs.append(Paragraph("Articles", mise.intertitre))
        if detail["nature"] == "annulation" and not detail["lignes"]:
            blocs.append(Paragraph(SANS_MOUVEMENT, mise.normal))
        elif not detail["lignes"]:
            blocs.append(Paragraph(AUCUN_ARTICLE, mise.normal))
        else:
            blocs.append(_tableau(detail, bon, mise, noms))
        blocs.append(_signatures(bon, mise))
        return blocs

    return fabriquer(format, document, contenu, imprime_le=imprime_le, entete=entete)
