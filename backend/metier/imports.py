"""Règles pures de l'import des articles (I-1) : chaque ligne lue est jugée ici.

Une ligne = son numéro dans Excel, le code, le nom et l'unité déjà lus en texte
(`None` pour une case vide). Le résultat sépare les articles à créer, les codes
déjà connus (signalés, ignorés) et les erreurs, chacune avec sa ligne et son champ.
Un code présent deux fois dans le fichier est une erreur qui bloque tout le fichier
(décision du porteur, 2026-11-28). Aucune lecture de fichier ni de base ici.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

UNITE_PAR_DEFAUT = "pièce"
LONGUEURS = {"code": 30, "nom": 200, "unite": 20}  # colonnes de `referentiels.Article`


@dataclass(frozen=True)
class ErreurDeLigne:
    ligne: int
    champ: str
    message: str


@dataclass(frozen=True)
class ArticleLu:
    ligne: int
    code: str
    nom: str
    unite: str


@dataclass(frozen=True)
class CodeConnu:
    ligne: int
    code: str


@dataclass
class ExamenArticles:
    a_creer: list[ArticleLu] = field(default_factory=list)
    deja_connus: list[CodeConnu] = field(default_factory=list)
    erreurs: list[ErreurDeLigne] = field(default_factory=list)


def controler_champs(ligne: int, valeurs: dict[str, str | None]) -> list[ErreurDeLigne]:
    """Champs obligatoires (code, nom) et longueurs ; l'unité vide prend « pièce »."""
    erreurs = []
    for champ in ("code", "nom"):
        if not valeurs.get(champ):
            erreurs.append(ErreurDeLigne(ligne, champ, "Cette case ne peut pas être vide."))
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
) -> ExamenArticles:
    """Juge les lignes `(numéro, code, nom, unité)` d'un fichier, face aux codes déjà connus."""
    examen = ExamenArticles()
    premiere_ligne_du_code: dict[str, int] = {}
    for ligne, code, nom, unite in lignes:
        erreurs = controler_champs(ligne, {"code": code, "nom": nom, "unite": unite})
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
        elif code in codes_connus:
            examen.deja_connus.append(CodeConnu(ligne, code))
        else:
            examen.a_creer.append(ArticleLu(ligne, code, nom, unite or UNITE_PAR_DEFAUT))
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
