"""Socle des documents PDF (ADR 0028, A-33) : feuille, police, en-tête, pied de page.

Un document = un `Document` (titre, numéro, détails de l'en-tête) et un contenu : une fonction
qui reçoit la `Mise` (styles et largeur utile de la feuille choisie) et rend les blocs de
ReportLab (Platypus). `fabriquer` assemble le tout :
- feuille A4 ou A5 (`format`), marges et tailles de texte propres à chacune ;
- en-tête dessiné sur chaque page : à gauche le bloc de la société (ADR 0029 : logo, nom,
  adresse, téléphone, NIF, RCCM), absent si `entete` est `None` ; à droite le titre, le
  numéro et les détails (site, date) ; un filet dessous ;
- pied : le numéro et l'heure d'impression à gauche, « Page x sur y » à droite (la toile
  garde les pages et les termine quand leur nombre est connu) ;
- police Noto Sans embarquée (`polices/`, SIL OFL 1.1) : les lettres du bambara (ɛ, ɔ, ɲ, ŋ)
  y sont, ce que les polices de base d'un PDF n'ont pas ;
- fichier reproductible (`invariant`) : rien ne dépend de l'heure de fabrication, sauf la
  mention « imprimé le », donnée par l'appelant.
Aucun signe dessiné, aucune couleur porteuse de sens (ADR 0021) : des mots.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Literal

from django.http import HttpResponse
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, A5, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate

from referentiels.services import lire_societe

from .ecriture import date_courte, texte

TYPE_PDF = "application/pdf"
POLICES = Path(__file__).resolve().parent / "polices"
POLICE = "NotoSans"
POLICE_GRASSE = "NotoSans-Bold"
pdfmetrics.registerFont(TTFont(POLICE, POLICES / "NotoSans-Regular.ttf"))
pdfmetrics.registerFont(TTFont(POLICE_GRASSE, POLICES / "NotoSans-Bold.ttf"))
pdfmetrics.registerFontFamily(
    POLICE, normal=POLICE, bold=POLICE_GRASSE, italic=POLICE, boldItalic=POLICE_GRASSE
)

Format = Literal["a4", "a5"]
FEUILLES = {"a4": A4, "a5": A5}
MARGES = {"a4": 15 * mm, "a5": 10 * mm}
CORPS = {"a4": 10, "a5": 8.5}  # taille du texte courant, en points
LOGO_HAUTEUR = {"a4": 18 * mm, "a5": 12 * mm}
LOGO_LARGEUR = {"a4": 40 * mm, "a5": 26 * mm}
FILET = colors.HexColor("#4b5563")  # gris foncé : lisible à l'impression en noir et blanc
FOND_DES_EN_TETES = colors.HexColor("#e5e7eb")
FICHIER_PDF = {
    "responses": {
        "200": {
            "description": "Document PDF",
            "content": {TYPE_PDF: {"schema": {"type": "string", "format": "binary"}}},
        }
    }
}


@dataclass(frozen=True)
class EnTete:
    """Le bloc de la société (ADR 0029) ; le document s'en passe quand il n'y en a pas."""

    nom: str
    adresse: str = ""
    telephone: str = ""
    nif: str = ""
    rccm: str = ""
    logo: bytes | None = None  # PNG ou JPEG, contrôlé par le serveur à l'envoi (M-26)


@dataclass(frozen=True)
class Document:
    """Ce que l'en-tête et le pied disent : « Bon de livraison », « LIV-12 », site, date."""

    titre: str
    numero: str
    details: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Mise:
    """Ce qu'un contenu sait de la feuille : sa largeur utile et ses styles."""

    format: Format
    largeur: float
    corps: float
    normal: ParagraphStyle
    gras: ParagraphStyle
    petit: ParagraphStyle
    a_droite: ParagraphStyle
    intertitre: ParagraphStyle


def styles(format: Format) -> dict[str, ParagraphStyle]:
    corps = CORPS[format]
    normal = ParagraphStyle("normal", fontName=POLICE, fontSize=corps, leading=corps * 1.3)
    return {
        "normal": normal,
        "gras": ParagraphStyle("gras", parent=normal, fontName=POLICE_GRASSE),
        "petit": ParagraphStyle(
            "petit", parent=normal, fontSize=corps - 1.5, leading=(corps - 1.5) * 1.3
        ),
        "a_droite": ParagraphStyle("a_droite", parent=normal, alignment=TA_RIGHT),
        "intertitre": ParagraphStyle(
            "intertitre",
            parent=normal,
            fontName=POLICE_GRASSE,
            fontSize=corps + 1.5,
            leading=(corps + 1.5) * 1.3,
            spaceBefore=corps * 0.8,
            spaceAfter=corps * 0.4,
        ),
    }


SUSPENSION = "\u2026"  # « … » : un texte de l'en-tête coupé à sa place (T1213)


def _au_plus(valeur: str, style: ParagraphStyle, largeur: float, lignes: int, prefixe: str = ""):
    """Le paragraphe de `prefixe` + `valeur` sur `lignes` lignes au plus : au-delà, la valeur est
    coupée et finit par « … » (T1213). Le nom de la société (200 caractères), son adresse (300),
    un nom de site long ne font jamais grossir l'en-tête au point de manger la page."""
    hauteur_max = lignes * style.leading + 0.5

    def paragraphe(t: str) -> Paragraph:
        return Paragraph(texte(prefixe + t), style)

    entier = paragraphe(valeur)
    if entier.wrap(largeur, 10_000)[1] <= hauteur_max:
        return entier
    bas, haut = 0, len(valeur)  # le plus long début de la valeur qui tient, « … » compris
    while bas < haut:
        milieu = (bas + haut + 1) // 2
        essai = paragraphe(valeur[:milieu].rstrip() + SUSPENSION)
        if essai.wrap(largeur, 10_000)[1] <= hauteur_max:
            bas = milieu
        else:
            haut = milieu - 1
    return paragraphe(valeur[:bas].rstrip() + SUSPENSION)


def _logo_lisible(octets: bytes) -> ImageReader | None:
    """Le logo décodé une fois, ou `None` s'il ne se décode pas : le bon sort alors sans lui
    (T1212). M-26 contrôle la structure du fichier, pas l'image : un PNG ou un JPEG accepté
    peut ne pas se décoder (données tronquées, compression fausse)."""
    try:
        image = Image.open(BytesIO(octets))
        image.load()
    except Exception:  # Pillow : UnidentifiedImageError, OSError, SyntaxError, ValueError…
        return None
    return ImageReader(image)


def entete_de_la_societe() -> EnTete | None:
    """L'en-tête tiré de la fiche de la société (ADR 0029, M-26), ou `None` sans fiche."""
    societe = lire_societe()
    if societe is None:
        return None
    return EnTete(
        nom=societe.nom,
        adresse=societe.adresse,
        telephone=societe.telephone,
        nif=societe.nif,
        rccm=societe.rccm,
        logo=societe.logo or None,
    )


class _EnTeteDessine:
    """L'en-tête mis en page une fois, dessiné sur chaque page."""

    def __init__(self, format: Format, feuille, document: Document, entete: EnTete | None):
        self.largeur_feuille, self.hauteur_feuille = feuille
        self.marge = MARGES[format]
        utile = self.largeur_feuille - 2 * self.marge
        corps = CORPS[format]
        st = styles(format)
        titre = ParagraphStyle(
            "titre", parent=st["gras"], fontSize=corps + 5, leading=(corps + 5) * 1.2
        )
        numero = ParagraphStyle(
            "numero", parent=st["gras"], fontSize=corps + 2, leading=(corps + 2) * 1.3
        )
        self.largeur_droite = utile * 0.42  # titre et détails courts : la société a le reste
        droite = [
            _au_plus(
                document.titre,
                ParagraphStyle("t", parent=titre, alignment=TA_RIGHT),
                self.largeur_droite,
                2,
            ),
            _au_plus(
                document.numero,
                ParagraphStyle("n", parent=numero, alignment=TA_RIGHT),
                self.largeur_droite,
                1,
            ),
            *[_au_plus(d, st["a_droite"], self.largeur_droite, 2) for d in document.details],
        ]
        self.logo = _logo_lisible(entete.logo) if entete is not None and entete.logo else None
        gauche: list[Paragraph] = []
        largeur_gauche = utile - self.largeur_droite - 4 * mm
        if entete is not None:
            if self.logo is not None:
                l_img, h_img = self.logo.getSize()
                echelle = min(LOGO_LARGEUR[format] / l_img, LOGO_HAUTEUR[format] / h_img)
                self.logo_taille = (l_img * echelle, h_img * echelle)
                largeur_gauche -= self.logo_taille[0] + 3 * mm
            gauche.append(_au_plus(entete.nom, numero, largeur_gauche, 2))
            if entete.adresse:
                gauche.append(_au_plus(entete.adresse, st["normal"], largeur_gauche, 2))
            if entete.telephone:
                gauche.append(
                    _au_plus(entete.telephone, st["normal"], largeur_gauche, 1, "Téléphone : ")
                )
            legaux = ", ".join(
                f"{nom} : {valeur}"
                for nom, valeur in (("NIF", entete.nif), ("RCCM", entete.rccm))
                if valeur
            )
            if legaux:
                gauche.append(_au_plus(legaux, st["petit"], largeur_gauche, 2))
        self.largeur_gauche = largeur_gauche
        self.gauche, self.droite = gauche, droite
        h_gauche = sum(p.wrap(largeur_gauche, self.hauteur_feuille)[1] for p in gauche)
        h_droite = sum(p.wrap(self.largeur_droite, self.hauteur_feuille)[1] for p in droite)
        h_logo = self.logo_taille[1] if self.logo else 0
        self.hauteur = max(h_gauche, h_droite, h_logo)
        self.pied = ParagraphStyle("pied", parent=st["petit"])

    def dessiner(self, toile: canvas.Canvas, _doc=None) -> None:
        haut = self.hauteur_feuille - self.marge
        x = self.marge
        if self.logo:
            l_img, h_img = self.logo_taille
            toile.drawImage(self.logo, x, haut - h_img, l_img, h_img, mask="auto")
            x += l_img + 3 * mm
        y = haut
        for p in self.gauche:
            p.wrap(self.largeur_gauche, self.hauteur_feuille)
            y -= p.height
            p.drawOn(toile, x, y)
        largeur_feuille = self.largeur_feuille
        y = haut
        for p in self.droite:
            p.wrap(self.largeur_droite, self.hauteur_feuille)
            y -= p.height
            p.drawOn(toile, largeur_feuille - self.marge - self.largeur_droite, y)
        toile.setStrokeColor(FILET)
        toile.setLineWidth(0.8)
        bas = haut - self.hauteur - 2 * mm
        toile.line(self.marge, bas, largeur_feuille - self.marge, bas)

    @property
    def marge_du_haut(self) -> float:
        return self.marge + self.hauteur + 6 * mm


def _toile_numerotee(pied: Callable[[canvas.Canvas, int, int], None]) -> type[canvas.Canvas]:
    """Une toile qui garde ses pages et ne les termine qu'à la fin, quand leur nombre est
    connu : « Page x sur y »."""

    class Toile(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages: list[dict] = []

        def showPage(self):  # noqa: N802 (nom imposé par ReportLab)
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for rang, etat in enumerate(self._pages, start=1):
                self.__dict__.update(etat)
                pied(self, rang, total)
                super().showPage()
            super().save()

    return Toile


def fabriquer(
    format: Format,
    document: Document,
    contenu: Callable[[Mise], list[Flowable]],
    *,
    imprime_le: datetime,
    entete: EnTete | None = None,
    en_largeur: bool = False,
) -> bytes:
    """Le PDF du document, sur une feuille A4 ou A5."""
    if format not in FEUILLES:
        raise ValueError(f"format inconnu : {format}")  # la route le refuse avant (422)
    feuille = landscape(FEUILLES[format]) if en_largeur else FEUILLES[format]
    tete = _EnTeteDessine(format, feuille, document, entete)
    marge = MARGES[format]
    largeur_feuille, _ = feuille
    st = styles(format)
    mise = Mise(
        format=format,
        largeur=largeur_feuille - 2 * marge,
        corps=CORPS[format],
        **st,
    )
    corps_pied = CORPS[format] - 1.5
    hauteur_pied = corps_pied * 1.3 + 3 * mm

    def pied(toile: canvas.Canvas, rang: int, total: int) -> None:
        toile.saveState()
        toile.setFont(POLICE, corps_pied)
        toile.setFillColor(colors.black)
        y = marge
        mention = f"Imprimé le {date_courte(imprime_le)}"
        if document.numero:
            mention = f"{document.numero}, {mention.lower()}"
        toile.drawString(marge, y, mention)
        toile.drawRightString(largeur_feuille - marge, y, f"Page {rang} sur {total}")
        toile.restoreState()

    tampon = BytesIO()
    gabarit = SimpleDocTemplate(
        tampon,
        pagesize=feuille,
        leftMargin=marge,
        rightMargin=marge,
        topMargin=tete.marge_du_haut,
        bottomMargin=marge + hauteur_pied,
        title=f"{document.titre} {document.numero}",
        author="Bayala Stock",
        invariant=True,
    )
    gabarit.build(
        contenu(mise),
        onFirstPage=tete.dessiner,
        onLaterPages=tete.dessiner,
        canvasmaker=_toile_numerotee(pied),
    )
    return tampon.getvalue()


def reponse_pdf(contenu: bytes, nom: str) -> HttpResponse:
    """Réponse 200 qui porte `<nom>.pdf`, à ouvrir dans un onglet (`inline`, E-46). Jamais
    gardée en cache : un bon change quand son document est remplacé (ADR 0020)."""
    reponse = HttpResponse(contenu, content_type=TYPE_PDF)
    reponse["Content-Disposition"] = f'inline; filename="{nom}.pdf"'
    reponse["Cache-Control"] = "private, no-store"
    return reponse
