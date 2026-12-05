"""Fiche de la société (ADR 0029, M-26) : le logo et le droit de modifier la fiche.

Le logo est jugé ici, sur ses octets, jamais sur le nom du fichier : PNG ou JPEG seulement,
200 Ko au plus, chaque côté de 16 à 2 000 pixels. La structure est lue sans décoder l'image
(bibliothèque standard seule) :

- PNG : la signature, l'en-tête `IHDR` bien formé, puis chaque bloc jusqu'à `IEND`, bornes
  et sommes de contrôle (CRC) comprises, avec au moins un bloc d'image `IDAT`, et rien après
  `IEND` (des octets en plus seraient gardés tels quels dans la base) ;
- JPEG : le début `FFD8`, les segments parcourus dans leurs bornes jusqu'au début des données
  (`SOS`), un segment de dimensions (`SOF`) avant elles, et la fin `FFD9`.

Ce contrôle ne prouve pas que l'image se décode jusqu'au bout : le décodage complet pourra
s'ajouter quand Pillow sera là (ADR 0028, A-33). Un SVG, et tout autre type, est refusé.
"""

import struct
import zlib

from .erreurs import RefusMetier

TAILLE_MAX_LOGO = 200 * 1024  # « 200 Ko », compté comme Windows l'affiche (T1180)
COTE_MIN_LOGO = 16
COTE_MAX_LOGO = 2000

PNG = "image/png"
JPEG = "image/jpeg"

DROIT_SOCIETE = "referentiels.gerer_societe"

SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"
DEBUT_JPEG = b"\xff\xd8\xff"
FIN_JPEG = b"\xff\xd9"
# Segments qui donnent les dimensions : C0 à CF, sauf C4 (tables de Huffman), C8 (réservé)
# et CC (codage arithmétique).
SOF = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
SANS_LONGUEUR = frozenset({0x01, *range(0xD0, 0xD8)})  # TEM et RST0 à RST7

MESSAGE_VIDE = "Le fichier du logo est vide."
MESSAGE_SVG = "Les images SVG ne sont pas acceptées : envoyez le logo en PNG ou en JPEG."
MESSAGE_TYPE = "Le logo doit être une image PNG ou JPEG : ce fichier n'en est pas une."
MESSAGE_ABIME = (
    "Le fichier du logo est abîmé ou incomplet : enregistrez-le de nouveau en PNG ou en JPEG."
)


class _Abime(Exception):
    """Structure de l'image fautive : devient `MESSAGE_ABIME`."""


def controler_logo(contenu: bytes) -> tuple[str, int, int]:
    """Juge un logo envoyé ; rend `(type, largeur, hauteur)`, le type étant `PNG` ou `JPEG`.

    Refus (`RefusMetier`, `details["champ"] == "logo"`) : fichier vide, plus de 200 Ko, SVG,
    autre type, structure abîmée ou tronquée, côté hors de 16 à 2 000 pixels."""
    if not contenu:
        raise _refus(MESSAGE_VIDE)
    if len(contenu) > TAILLE_MAX_LOGO:
        ko = -(-len(contenu) // 1024)
        raise _refus(f"Le logo pèse {ko} Ko : 200 Ko au plus.")
    try:
        if contenu.startswith(SIGNATURE_PNG):
            type_, (largeur, hauteur) = PNG, _dimensions_png(contenu)
        elif contenu.startswith(DEBUT_JPEG):
            type_, (largeur, hauteur) = JPEG, _dimensions_jpeg(contenu)
        elif _ressemble_a_svg(contenu):
            raise _refus(MESSAGE_SVG)
        else:
            raise _refus(MESSAGE_TYPE)
    except _Abime, struct.error:
        raise _refus(MESSAGE_ABIME) from None
    for cote in (largeur, hauteur):
        if not COTE_MIN_LOGO <= cote <= COTE_MAX_LOGO:
            raise _refus(
                f"Le logo mesure {largeur} pixels de large sur {hauteur} de haut : chaque côté "
                "doit faire de 16 à 2 000 pixels."
            )
    return type_, largeur, hauteur


def controler_droit_societe(autorise: bool) -> None:
    """Modifier la fiche de la société : le droit `referentiels.gerer_societe`, hors des groupes
    proposés, donc le superutilisateur seul tant qu'il ne le donne pas (ADR 0029)."""
    if not autorise:
        raise RefusMetier(
            "Vous n'avez pas le droit de modifier la fiche de la société.", droit=DROIT_SOCIETE
        )


def _refus(message: str) -> RefusMetier:
    return RefusMetier(message, champ="logo")


def _ressemble_a_svg(contenu: bytes) -> bool:
    """Un SVG est du texte : `<svg` dans son début, après un éventuel prologue XML."""
    debut = contenu[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return debut.startswith(b"<") and b"<svg" in debut


def _dimensions_png(contenu: bytes) -> tuple[int, int]:
    position = len(SIGNATURE_PNG)
    premier, idat = True, False
    while True:
        if position + 12 > len(contenu):
            raise _Abime  # tronqué avant `IEND`
        longueur, nom = struct.unpack_from(">I4s", contenu, position)
        fin = position + 12 + longueur
        if fin > len(contenu):
            raise _Abime
        donnees = contenu[position + 8 : fin - 4]
        (crc,) = struct.unpack_from(">I", contenu, fin - 4)
        if zlib.crc32(nom + donnees) != crc:
            raise _Abime
        if premier:
            if nom != b"IHDR" or longueur != 13:
                raise _Abime
            largeur, hauteur, profondeur, couleur, compression, filtre, entrelacement = (
                struct.unpack(">IIBBBBB", donnees)
            )
            if (
                profondeur not in (1, 2, 4, 8, 16)
                or couleur not in (0, 2, 3, 4, 6)
                or (compression, filtre) != (0, 0)
                or entrelacement not in (0, 1)
            ):
                raise _Abime
            premier = False
        elif nom == b"IDAT":
            idat = True
        elif nom == b"IEND":
            if not idat or fin != len(contenu):
                raise _Abime  # sans image, ou suivi d'octets en plus
            return largeur, hauteur
        position = fin


def _dimensions_jpeg(contenu: bytes) -> tuple[int, int]:
    if not contenu.endswith(FIN_JPEG):
        raise _Abime  # tronqué
    position, dimensions = 2, None
    while True:
        if position + 2 > len(contenu) or contenu[position] != 0xFF:
            raise _Abime
        while position + 1 < len(contenu) and contenu[position + 1] == 0xFF:
            position += 1  # octets de remplissage
        if position + 2 > len(contenu):
            raise _Abime
        marqueur = contenu[position + 1]
        if marqueur in SANS_LONGUEUR:
            position += 2
            continue
        if marqueur in (0xD8, 0xD9):
            raise _Abime  # début ou fin avant les données de l'image
        (longueur,) = struct.unpack_from(">H", contenu, position + 2)
        fin = position + 2 + longueur
        if longueur < 2 or fin > len(contenu):
            raise _Abime
        if marqueur in SOF:
            if longueur < 8:
                raise _Abime
            hauteur, largeur = struct.unpack_from(">HH", contenu, position + 5)
            dimensions = (largeur, hauteur)
        elif marqueur == 0xDA:  # SOS : les données de l'image suivent
            if dimensions is None:
                raise _Abime
            return dimensions
        position = fin
