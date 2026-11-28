"""Import des articles (I-1) : aperçu sans rien écrire, puis validation en une transaction.

La validation relit le fichier et refait tous les contrôles : l'aperçu ne laisse rien
au serveur. Refus, dans l'ordre : fichier déjà importé (empreinte, T350), erreurs de
lignes (rien n'est écrit), aucun article à créer. Les articles se créent par
`bulk_create` : le déclencheur d'audit, ligne par ligne, journalise chacun avec
l'auteur de la session (ADR 0005). Une ligne sans code reçoit un code de la séquence
(`ART-00001`, ADR 0017) ; un code du fichier est gardé. Le fichier est gardé après
l'enregistrement.
"""

import logging
from dataclasses import dataclass
from io import BytesIO

from django.db import IntegrityError, transaction
from openpyxl import Workbook
from openpyxl.styles import Font

from imports import conservation
from imports.lecture import (
    ColonneAttendue,
    FichierRecu,
    Lecture,
    en_texte,
    lire_feuille,
    lire_lignes,
    refuser_les_erreurs,
)
from metier.erreurs import RefusMetier
from metier.imports import UNITE_PAR_DEFAUT, ExamenArticles, examiner_articles
from referentiels.models import Article, Unite, tirer_codes

NATURE = "articles"
COLONNES = (
    ColonneAttendue("code", "code", obligatoire=False),
    ColonneAttendue("nom", "nom"),
    ColonneAttendue("unite", "unité", obligatoire=False),
)
MESSAGE_RIEN_A_CREER = "Aucun article à créer : tous les codes du fichier sont déjà connus."
MESSAGE_CONCURRENCE = "Un autre import vient de créer certains de ces codes : relancez l'aperçu."

journal = logging.getLogger(__name__)


@dataclass
class Examen:
    fichier: FichierRecu
    lecture: Lecture
    resultat: ExamenArticles
    deja_importe_le: object  # datetime | None

    def erreurs(self) -> list[dict]:
        return [self.lecture.erreur(e.ligne, e.champ, e.message) for e in self.resultat.erreurs]


def examiner(recu: FichierRecu) -> Examen:
    """Lit et juge le fichier, sans rien écrire."""
    lecture = lire_lignes(lire_feuille(recu), COLONNES)
    lignes = [
        (
            ligne.numero,
            en_texte(ligne.valeurs.get("code")),
            en_texte(ligne.valeurs.get("nom")),
            en_texte(ligne.valeurs.get("unite")),
        )
        for ligne in lecture.lignes
        if not ligne.vide
    ]
    codes = {code for _, code, _, _ in lignes if code}
    connus = set(Article.objects.filter(code__in=codes).values_list("code", flat=True))
    return Examen(
        recu,
        lecture,
        examiner_articles(
            lignes, connus, Unite.objects.filter(archive=False).values_list("nom", flat=True)
        ),
        conservation.importe_le(NATURE, recu.empreinte),
    )


@dataclass(frozen=True)
class Resultat:
    crees: int
    deja_connus: int
    fichier_conserve: bool


def importer(recu: FichierRecu) -> Resultat:
    """Valide l'import : tout ou rien, puis garde le fichier sous son empreinte."""
    examen = examiner(recu)
    if examen.deja_importe_le is not None:
        raise RefusMetier(conservation.message_deja_importe(examen.deja_importe_le))
    refuser_les_erreurs(examen.erreurs())
    a_creer = examen.resultat.a_creer
    if not a_creer:
        raise RefusMetier(MESSAGE_RIEN_A_CREER)
    try:
        with transaction.atomic():
            neufs = iter(tirer_codes("referentiels_code_article", sum(not a.code for a in a_creer)))
            Article.objects.bulk_create(
                Article(code=a.code or next(neufs), nom=a.nom, unite_id=a.unite) for a in a_creer
            )
    except IntegrityError as erreur:  # deux validations en même temps : codes uniques
        raise RefusMetier(MESSAGE_CONCURRENCE) from erreur
    try:
        conservation.conserver(NATURE, recu.empreinte, recu.contenu)
        conserve = True
    except OSError:
        journal.exception("Fichier d'import non conservé : %s", recu.empreinte)
        conserve = False
    return Resultat(len(a_creer), len(examen.resultat.deja_connus), conserve)


def gabarit() -> bytes:
    """Le classeur à remplir : en-têtes en gras, code au format texte, une feuille d'aide."""
    livre = Workbook()
    feuille = livre.active
    feuille.title = "Articles"
    feuille.append([c.titre for c in COLONNES])
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    feuille.freeze_panes = "A2"
    for lettre, largeur in (("A", 16), ("B", 40), ("C", 12)):
        feuille.column_dimensions[lettre].width = largeur
    feuille.column_dimensions["A"].number_format = "@"  # « 007 » garde ses zéros
    aide = livre.create_sheet("Aide")
    for ligne in (
        "Une ligne par article, à partir de la ligne 2 de la feuille « Articles ».",
        "code : facultatif ; vide, le serveur en donne un (ART-00001). Un code rempli est gardé :",
        "  30 caractères au plus, une seule fois dans le fichier, jamais de la forme ART-123.",
        "nom : obligatoire, 200 caractères au plus.",
        f"unité : facultative ; vide, elle vaut « {UNITE_PAR_DEFAUT} ». Sinon, une unité connue",
        "  (liste dans l'admin), majuscules et minuscules indifférentes.",
        "Un code déjà connu est signalé et ignoré : l'article existant ne change pas.",
    ):
        aide.append([ligne])
    aide.column_dimensions["A"].width = 90
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()
