"""Règles pures de l'import des articles (I-1) : chaque ligne lue est jugée ici.

Une ligne = son numéro dans Excel, le code, le nom et l'unité déjà lus en texte
(`None` pour une case vide). Le résultat sépare les articles à créer, les codes
déjà connus (signalés, ignorés) et les erreurs, chacune avec sa ligne et son champ.
Un code présent deux fois dans le fichier est une erreur qui bloque tout le fichier
(décision du porteur, 2026-11-28). Le code est facultatif (ADR 0017, point 2) : une case
vide recevra un code généré à l'enregistrement ; un code de la forme `ART-<chiffres>`,
réservé à la séquence, est refusé. L'unité est choisie parmi les unités non archivées,
sans égard à la casse ni aux espaces en trop. Aucune lecture de fichier ni de base ici.
"""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import DECIMALES, MESSAGE_DECIMALES, lire_quantite_ou_zero

UNITE_PAR_DEFAUT = "pièce"
LONGUEURS = {"code": 30, "nom": 200, "unite": 20}  # colonnes de `referentiels.Article`
CODE_RESERVE = re.compile(r"ART-[0-9]+", re.IGNORECASE)
MESSAGE_CODE_RESERVE = "Un code de la forme ART-… est donné par le serveur : laissez la case vide."


@dataclass(frozen=True)
class ErreurDeLigne:
    ligne: int
    champ: str
    message: str


@dataclass(frozen=True)
class ArticleLu:
    ligne: int
    code: str  # vide : un code sera généré à l'enregistrement
    nom: str
    unite: str  # nom de l'unité, tel qu'il est en base


@dataclass(frozen=True)
class CodeConnu:
    ligne: int
    code: str


@dataclass
class ExamenArticles:
    a_creer: list[ArticleLu] = field(default_factory=list)
    deja_connus: list[CodeConnu] = field(default_factory=list)
    erreurs: list[ErreurDeLigne] = field(default_factory=list)


def cle_d_unite(nom: str) -> str:
    """Le nom d'une unité sans casse ni espaces en trop : « Pièce  » et « pièce » se valent."""
    return " ".join(nom.split()).casefold()


def controler_champs(ligne: int, valeurs: dict[str, str | None]) -> list[ErreurDeLigne]:
    """Nom obligatoire, longueurs, code réservé à la séquence ; l'unité vide prend « pièce »."""
    erreurs = []
    if not valeurs.get("nom"):
        erreurs.append(ErreurDeLigne(ligne, "nom", "Cette case ne peut pas être vide."))
    code = valeurs.get("code")
    if code and CODE_RESERVE.fullmatch(code):
        erreurs.append(ErreurDeLigne(ligne, "code", MESSAGE_CODE_RESERVE))
    for champ, plafond in LONGUEURS.items():
        valeur = valeurs.get(champ)
        if valeur and len(valeur) > plafond:
            erreurs.append(
                ErreurDeLigne(ligne, champ, f"Cette case a {plafond} caractères au plus.")
            )
    return erreurs


def examiner_articles(
    lignes: Iterable[tuple[int, str | None, str | None, str | None]],
    codes_connus: set[str],
    unites: Iterable[str],
) -> ExamenArticles:
    """Juge les lignes `(numéro, code, nom, unité)` d'un fichier, face aux codes déjà connus
    et aux noms des unités non archivées (`unites`)."""
    examen = ExamenArticles()
    unite_de_la_cle = {cle_d_unite(nom): nom for nom in unites}
    premiere_ligne_du_code: dict[str, int] = {}
    for ligne, code, nom, unite in lignes:
        erreurs = controler_champs(ligne, {"code": code, "nom": nom, "unite": unite})
        unite_en_base = unite_de_la_cle.get(cle_d_unite(unite or UNITE_PAR_DEFAUT))
        if unite_en_base is None and not any(e.champ == "unite" for e in erreurs):
            message = (
                f"Unité inconnue ou archivée : « {unite or UNITE_PAR_DEFAUT} » ; "
                "ajoutez-la dans l'admin ou corrigez la case."
            )
            erreurs.append(ErreurDeLigne(ligne, "unite", message))
        if code and code in premiere_ligne_du_code:
            erreurs.append(
                ErreurDeLigne(
                    ligne,
                    "code",
                    f"Le code « {code} » figure déjà ligne {premiere_ligne_du_code[code]}.",
                )
            )
        elif code:
            premiere_ligne_du_code[code] = ligne
        if erreurs:
            examen.erreurs += erreurs
        elif code and code in codes_connus:
            examen.deja_connus.append(CodeConnu(ligne, code))
        else:
            examen.a_creer.append(ArticleLu(ligne, code or "", nom, unite_en_base))
    return examen


# Import des clients (I-2) ------------------------------------------------------------
#
# Une ligne = son numéro, le nom, le téléphone et le quartier lus en texte. Un doublon
# (même nom, même téléphone, T27) est signalé et n'est pas créé, qu'il soit déjà en base
# (archivé compris) ou plus haut dans le fichier ; il ne bloque pas le fichier (T370).

LONGUEURS_CLIENT = {"nom": 200, "telephone": 30, "quartier": 100}  # `referentiels.Client`


@dataclass(frozen=True)
class ClientLu:
    ligne: int
    nom: str
    telephone: str
    quartier: str


@dataclass(frozen=True)
class DoublonClient:
    ligne: int
    nom: str
    telephone: str
    deja_ligne: int | None  # ligne du fichier qui le porte déjà ; `None` : déjà en base


@dataclass
class ExamenClients:
    a_creer: list[ClientLu] = field(default_factory=list)
    doublons: list[DoublonClient] = field(default_factory=list)
    erreurs: list[ErreurDeLigne] = field(default_factory=list)


def cle_de_client(nom: str | None, telephone: str | None) -> tuple[str, str]:
    """Le nom sans casse ni espaces en trop, le téléphone réduit à ses chiffres (T370)."""
    return (
        " ".join((nom or "").split()).casefold(),
        "".join(c for c in telephone or "" if c in "0123456789"),
    )


def examiner_clients(
    lignes: Iterable[tuple[int, str | None, str | None, str | None]],
    cles_connues: set[tuple[str, str]],
) -> ExamenClients:
    """Juge les lignes `(numéro, nom, téléphone, quartier)` face aux clients déjà connus."""
    examen = ExamenClients()
    ligne_de_la_cle: dict[tuple[str, str], int] = {}
    for ligne, nom, telephone, quartier in lignes:
        valeurs = {"nom": nom, "telephone": telephone, "quartier": quartier}
        erreurs = [] if nom else [ErreurDeLigne(ligne, "nom", "Cette case ne peut pas être vide.")]
        for champ, plafond in LONGUEURS_CLIENT.items():
            valeur = valeurs[champ]
            if valeur and len(valeur) > plafond:
                erreurs.append(
                    ErreurDeLigne(ligne, champ, f"Cette case a {plafond} caractères au plus.")
                )
        if erreurs:
            examen.erreurs += erreurs
            continue
        cle = cle_de_client(nom, telephone)
        if cle in cles_connues or cle in ligne_de_la_cle:
            examen.doublons.append(
                DoublonClient(ligne, nom, telephone or "", ligne_de_la_cle.get(cle))
            )
            continue
        ligne_de_la_cle[cle] = ligne
        examen.a_creer.append(ClientLu(ligne, nom, telephone or "", quartier or ""))
    return examen


# I-3 : stock initial d'un site. Une ligne = son numéro dans Excel, le code lu en texte et
# la valeur brute de la case de quantité (jamais `en_texte` : 12.5 ne doit pas devenir
# un texte). Une case vide vaut zéro et se compte à part (H61) ; une ligne à zéro reste
# lue (son article doit exister), le service l'ignorera (T93).

ECART_FLOTTANT = 1e-9  # bruit d'un flottant d'Excel : 12.299999999999999 vaut 12.30 (T376)
MESSAGE_VIRGULE = "Une quantité s'écrit avec un point (12.5), ou la case se met au format nombre."


def quantite_de_case(valeur: object) -> Decimal | None:
    """La quantité d'une case lue par openpyxl, `None` pour une case vide, ou `RefusMetier`.

    Un flottant est arrondi à deux décimales (ADR 0017) s'il en est à moins de `ECART_FLOTTANT`,
    refusé sinon (T376) ; un texte avec une virgule est refusé (T375) ; le reste
    (entier, texte « 12.5 ») est jugé par `lire_quantite_ou_zero`, comme une saisie."""
    if valeur is None:
        return None
    if isinstance(valeur, float):
        if not math.isfinite(valeur):
            raise RefusMetier("Une quantité doit être un nombre fini.")
        arrondi = round(valeur, DECIMALES)
        if abs(valeur - arrondi) >= ECART_FLOTTANT:
            raise RefusMetier(MESSAGE_DECIMALES)
        # Sans `quantize` ici : un très grand nombre est refusé par le plafond, pas par
        # une erreur de `decimal` (1e30 dépasse la précision).
        valeur = Decimal(repr(abs(arrondi) if arrondi == 0 else arrondi))
    elif isinstance(valeur, str) and "," in valeur:
        raise RefusMetier(MESSAGE_VIRGULE)
    return lire_quantite_ou_zero(valeur)


@dataclass(frozen=True)
class QuantiteLue:
    ligne: int
    code: str
    quantite: Decimal  # 0.000 pour une case vide
    vide: bool  # la case de quantité était vide


@dataclass(frozen=True)
class ControleStockInitial:
    """Rapport de contrôle, à comparer au fichier : lignes lues, articles de quantité non
    nulle, lignes à zéro écrit, cases de quantité vides (H61), total des quantités."""

    lignes: int
    articles: int
    zeros: int
    cases_vides: int
    total: Decimal


@dataclass
class ExamenStockInitial:
    lignes: list[QuantiteLue] = field(default_factory=list)
    erreurs: list[ErreurDeLigne] = field(default_factory=list)

    @property
    def controle(self) -> ControleStockInitial:
        return ControleStockInitial(
            lignes=len(self.lignes),
            articles=sum(1 for q in self.lignes if q.quantite != 0),
            zeros=sum(1 for q in self.lignes if q.quantite == 0 and not q.vide),
            cases_vides=sum(1 for q in self.lignes if q.vide),
            total=sum((q.quantite for q in self.lignes), Decimal("0.000")),
        )


def examiner_stock_initial(
    lignes: Iterable[tuple[int, str | None, object]],
    codes_connus: set[str],
) -> ExamenStockInitial:
    """Juge les lignes `(numéro, code, quantité brute)` face aux codes connus : code vide,
    en double ou inconnu, quantité refusée ; chaque erreur garde sa ligne et son champ."""
    examen = ExamenStockInitial()
    premiere_ligne_du_code: dict[str, int] = {}
    for ligne, code, brute in lignes:
        erreurs = []
        if not code:
            erreurs.append(ErreurDeLigne(ligne, "code", "Cette case ne peut pas être vide."))
        elif code in premiere_ligne_du_code:
            message = f"Le code « {code} » figure déjà ligne {premiere_ligne_du_code[code]}."
            erreurs.append(ErreurDeLigne(ligne, "code", message))
        else:
            premiere_ligne_du_code[code] = ligne
            if code not in codes_connus:
                message = f"Article inconnu : aucun article n'a le code « {code} »."
                erreurs.append(ErreurDeLigne(ligne, "code", message))
        try:
            quantite = quantite_de_case(brute)
        except RefusMetier as refus:
            erreurs.append(ErreurDeLigne(ligne, "quantite", refus.message))
            quantite = None
        if erreurs:
            examen.erreurs += erreurs
        else:
            vide = quantite is None
            examen.lignes.append(QuantiteLue(ligne, code, quantite or Decimal("0.000"), vide))
    return examen
