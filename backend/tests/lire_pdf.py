"""Relire un PDF de ReportLab dans un test, sans dépendance (A-33) : taille et texte des pages.

Ce que ReportLab écrit, et que cette aide suppose (les tests de `test_documents_pdf.py` le
gardent : s'il changeait, ils ne reliraient plus rien) :
- chaque page porte sa `/MediaBox` et ses `/Contents` ; `/Kids` donne leur ordre ;
- les flux sont en `/ASCII85Decode` et `/FlateDecode` (zlib), ou en clair ;
- une police embarquée est découpée en sous-ensembles (`/F2+0`, `/F2+1`) dont le texte est un
  code d'un octet par glyphe ; la table `/ToUnicode` de chaque sous-ensemble le traduit.
Ce n'est pas un lecteur de PDF : il ne lit que ce que ReportLab produit, et il lit l'ordre du
texte, pas sa place sur la page (deux cellules voisines se suivent, une coupure de ligne dans une
cellule donne un retour à la ligne). Un glyphe absent de la police se relit « \x00 ».
"""

import base64
import re
import zlib
from dataclasses import dataclass

OBJET = re.compile(rb"(\d+) 0 obj(.*?)endobj", re.S)
FLUX = re.compile(rb"<<(.*)>>\s*stream\r?\n", re.S)  # données : `/Length` octets après
REF_POLICE = re.compile(rb"/(F\d+(?:\+\d+)?) (\d+) 0 R")
PAIRE = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")
# Opérateurs de texte : chaîne (« (…) Tj »), tableau (« […] TJ »), police, passage à la ligne.
JETON = re.compile(
    rb"\((?P<chaine>(?:\\.|[^\\)])*)\)\s*(?P<op>Tj|')"
    rb"|\[(?P<tableau>(?:\((?:\\.|[^\\)])*\)|[^\]])*)\]\s*TJ"
    rb"|/(?P<police>[\w+]+)\s+[\d.]+\s+Tf"
    rb"|(?P<ligne>\bT\*|\bTd\b|\bTD\b|\bTm\b|\bET\b)",  # « \b » après « * » ne marche pas
    re.S,
)
CHAINE = re.compile(rb"\((?:\\.|[^\\)])*\)", re.S)


@dataclass
class Page:
    largeur: float
    hauteur: float
    texte: str


def _objets(pdf: bytes) -> dict[int, bytes]:
    return {int(m.group(1)): m.group(2) for m in OBJET.finditer(pdf)}


def _contenu(corps: bytes) -> bytes:
    trouve = FLUX.search(corps)
    if trouve is None:
        return b""
    dico = trouve.group(1)
    longueur = int(re.search(rb"/Length (\d+)", dico).group(1))
    donnees = corps[trouve.end() : trouve.end() + longueur]
    if b"ASCII85Decode" in dico:
        donnees = base64.a85decode(donnees.strip(), adobe=True)
    if b"FlateDecode" in dico:
        donnees = zlib.decompress(donnees)
    return donnees


def _octets(chaine: bytes) -> bytes:
    """Une chaîne littérale d'un PDF : « \\ddd » en octal, « \\( », « \\) », « \\\\ »."""
    sortie, i = bytearray(), 0
    while i < len(chaine):
        c = chaine[i]
        if c == 0x5C and i + 1 < len(chaine):
            suivant = chaine[i + 1 : i + 4]
            octal = re.match(rb"[0-7]{1,3}", suivant)
            if octal:
                sortie.append(int(octal.group(), 8))
                i += 1 + len(octal.group())
                continue
            echappe = {ord("n"): 10, ord("r"): 13, ord("t"): 9}.get(chaine[i + 1], chaine[i + 1])
            sortie.append(echappe)
            i += 2
            continue
        sortie.append(c)
        i += 1
    return bytes(sortie)


def _table_unicode(objets: dict[int, bytes], police: bytes) -> dict[int, str] | None:
    tounicode = re.search(rb"/ToUnicode (\d+) 0 R", police)
    if tounicode is None:
        return None
    cmap = _contenu(objets[int(tounicode.group(1))])
    return {
        int(code, 16): bytes.fromhex(unicode.decode()).decode("utf-16-be")
        for code, unicode in PAIRE.findall(cmap.split(b"endcodespacerange", 1)[-1])
    }


def plat(texte: str) -> str:
    """Le texte sur une ligne : une cellule coupée sur deux lignes se relit d'un trait. Seuls
    l'espace et le retour à la ligne se fondent ; l'espace fine des milliers reste."""
    return re.sub(r"[ \n]+", " ", texte).strip()


def pages(pdf: bytes) -> list[Page]:
    objets = _objets(pdf)
    tables: dict[str, dict[int, str] | None] = {}
    for corps in objets.values():
        for nom, numero in REF_POLICE.findall(corps):
            police = objets.get(int(numero), b"")
            if b"/Font" in police:
                tables[nom.decode()] = _table_unicode(objets, police)
    racine = next(c for c in objets.values() if re.search(rb"/Type /Pages\b", c))
    enfants = [
        int(n) for n in re.findall(rb"(\d+) 0 R", racine.split(b"/Kids", 1)[1].split(b"]")[0])
    ]
    sortie = []
    for numero in enfants:
        page = objets[numero]
        boite = [float(x) for x in re.search(rb"/MediaBox \[([^\]]*)\]", page).group(1).split()]
        flux = b"".join(_contenu(objets[int(n)]) for n in re.findall(rb"/Contents (\d+) 0 R", page))
        sortie.append(Page(boite[2] - boite[0], boite[3] - boite[1], _texte(flux, tables)))
    return sortie


def _texte(flux: bytes, tables: dict[str, dict[int, str] | None]) -> str:
    table: dict[int, str] | None = None
    lignes, courante = [], []

    def decoder(chaine: bytes) -> str:
        octets = _octets(chaine)
        if table is None:  # police de base : WinAnsi, lisible en latin-1 pour l'ASCII
            return octets.decode("latin-1")
        return "".join(table.get(o, "\ufffd") for o in octets)

    for m in JETON.finditer(flux):
        if m.group("police"):
            table = tables.get(m.group("police").decode())
        elif m.group("chaine") is not None:
            courante.append(decoder(m.group("chaine")))
        elif m.group("tableau") is not None:
            courante.extend(decoder(c[1:-1]) for c in CHAINE.findall(m.group("tableau")))
        elif m.group("ligne") and courante:
            lignes.append("".join(courante))
            courante = []
    if courante:
        lignes.append("".join(courante))
    return "\n".join(lignes)
