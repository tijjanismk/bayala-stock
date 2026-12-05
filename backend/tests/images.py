"""Petites images fabriquées octet par octet pour les tests du logo (M-26), sans Pillow.

Elles ont la structure que `metier.societe.controler_logo` lit : signature, en-tête,
blocs ou segments, fin. Elles ne sont pas faites pour être affichées.
"""

import struct
import zlib


def bloc_png(nom: bytes, donnees: bytes) -> bytes:
    return (
        struct.pack(">I", len(donnees))
        + nom
        + donnees
        + struct.pack(">I", zlib.crc32(nom + donnees))
    )


def png(largeur: int = 64, hauteur: int = 32, *, remplissage: int = 0) -> bytes:
    """Un PNG en niveaux de gris ; `remplissage` ajoute un bloc `tEXt` pour l'alourdir."""
    entete = struct.pack(">IIBBBBB", largeur, hauteur, 8, 0, 0, 0, 0)
    blocs = bloc_png(b"IHDR", entete)
    if remplissage:
        blocs += bloc_png(b"tEXt", b"Commentaire\x00" + b"a" * remplissage)
    blocs += bloc_png(b"IDAT", zlib.compress(b"\x00" * 16)) + bloc_png(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + blocs


def segment_jpeg(marqueur: int, donnees: bytes) -> bytes:
    return bytes([0xFF, marqueur]) + struct.pack(">H", len(donnees) + 2) + donnees


def jpeg(largeur: int = 64, hauteur: int = 32, *, sof: int = 0xC0) -> bytes:
    """Un JPEG d'une composante : APP0, SOF (dimensions), SOS, quelques données, fin."""
    return (
        b"\xff\xd8"
        + segment_jpeg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
        + segment_jpeg(sof, struct.pack(">BHHB", 8, hauteur, largeur, 1) + b"\x01\x11\x00")
        + segment_jpeg(0xDA, b"\x01\x01\x00\x00\x3f\x00")
        + b"\x12\x34\x56\x78"
        + b"\xff\xd9"
    )


SVG = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32"></svg>\n'
)
