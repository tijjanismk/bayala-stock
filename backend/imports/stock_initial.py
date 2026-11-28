"""Import du stock initial d'un site (I-3) : aperçu sans rien écrire, puis validation.

Le fichier est lu par le mécanisme commun (`imports/lecture.py`), colonnes « code » et
« quantité » ; la quantité est prise sur la valeur brute de la case (`metier/imports.py`,
jamais `en_texte`). Codes vides, en double ou inconnus et quantités refusées sont tous
listés avec leur ligne, et rien n'est écrit. Sinon les paires (article, quantité) partent
au geste de M-5 (`stock.stock_initial.importer_stock_initial`), un seul appel, une seule
transaction, un site : il juge droit, périmètre, site déjà fait (H34, T92), fichier déjà
servi à un autre site (H61), date et archivage ; aucune de ces règles n'est recopiée ici.
Ses refus de ligne sont ramenés aux numéros de ligne du fichier. Le fichier est gardé
sous son empreinte après l'enregistrement (`imports/conservation.py`).
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from uuid import UUID

from django.db.models import Count, Sum
from openpyxl import Workbook
from openpyxl.styles import Font

from config.horloge import dater
from imports import conservation
from imports.lecture import (
    MESSAGE_ERREURS,
    ColonneAttendue,
    FichierRecu,
    Lecture,
    en_texte,
    lire_feuille,
    lire_lignes,
    refuser_les_erreurs,
)
from metier.erreurs import RefusMetier
from metier.imports import ControleStockInitial, ExamenStockInitial, examiner_stock_initial
from referentiels.models import Article, Site
from stock.models import Mouvement
from stock.stock_initial import importer_stock_initial

NATURE = "stock_initial"
COLONNES = (
    ColonneAttendue("code", "code"),
    ColonneAttendue("quantite", "quantité"),
)

journal = logging.getLogger(__name__)


@dataclass
class Examen:
    fichier: FichierRecu
    lecture: Lecture
    resultat: ExamenStockInitial
    articles: dict[str, Article]  # code → article, codes connus du fichier

    def erreurs(self) -> list[dict]:
        return [self.lecture.erreur(e.ligne, e.champ, e.message) for e in self.resultat.erreurs]


def examiner(recu: FichierRecu) -> Examen:
    """Lit et juge le fichier, sans rien écrire."""
    lecture = lire_lignes(lire_feuille(recu), COLONNES)
    lignes = [
        (ligne.numero, en_texte(ligne.valeurs.get("code")), ligne.valeurs.get("quantite"))
        for ligne in lecture.lignes
        if not ligne.vide
    ]
    codes = {code for _, code, _ in lignes if code}
    articles = {a.code: a for a in Article.objects.filter(code__in=codes)}
    return Examen(recu, lecture, examiner_stock_initial(lignes, set(articles)), articles)


@dataclass(frozen=True)
class Enregistre:
    """Ce que la base a écrit, relu des mouvements de l'opération."""

    articles: int
    total: Decimal


@dataclass(frozen=True)
class Resultat:
    operation_id: int
    site: Site
    deja_enregistree: bool
    fichier: ControleStockInitial
    enregistre: Enregistre
    fichier_conserve: bool


def importer(utilisateur, *, site: Site, cle: UUID, recu: FichierRecu) -> Resultat:
    """Valide l'import : tout ou rien, par le geste de M-5, puis garde le fichier."""
    examen = examiner(recu)
    refuser_les_erreurs(examen.erreurs())
    lues = examen.resultat.lignes
    paires = [(examen.articles[q.code].pk, q.quantite) for q in lues]
    try:
        enregistrement = importer_stock_initial(
            utilisateur,
            site=site,
            **dater(None),
            cle=cle,
            lignes=paires,
            nom_fichier=recu.nom,
            empreinte=recu.empreinte,
        )
    except RefusMetier as refus:
        lignes = refus.details.get("lignes")
        if not lignes:
            raise
        # Rang des paires envoyées → ligne du fichier (zéros compris, T92).
        raise RefusMetier(
            MESSAGE_ERREURS,
            lignes=[
                examen.lecture.erreur(lues[ligne["rang"] - 1].ligne, "code", ligne["message"])
                for ligne in lignes
            ],
        ) from refus
    operation = enregistrement.operation
    somme = Mouvement.objects.filter(operation=operation).aggregate(
        articles=Count("id"), total=Sum("quantite")
    )
    try:
        conservation.conserver(NATURE, recu.empreinte, recu.contenu)
        conserve = True
    except OSError:
        journal.exception("Fichier d'import non conservé : %s", recu.empreinte)
        conserve = False
    return Resultat(
        operation_id=operation.pk,
        site=operation.site,
        deja_enregistree=enregistrement.deja_enregistree,
        fichier=examen.resultat.controle,
        enregistre=Enregistre(somme["articles"], somme["total"] or Decimal("0.000")),
        fichier_conserve=conserve,
    )


def gabarit() -> bytes:
    """Le classeur à remplir : en-têtes en gras, code au format texte, une feuille d'aide."""
    livre = Workbook()
    feuille = livre.active
    feuille.title = "Stock initial"
    feuille.append([c.titre for c in COLONNES])
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    feuille.freeze_panes = "A2"
    for lettre, largeur in (("A", 16), ("B", 14)):
        feuille.column_dimensions[lettre].width = largeur
    feuille.column_dimensions["A"].number_format = "@"  # « 007 » garde ses zéros
    aide = livre.create_sheet("Aide")
    for ligne in (
        "Une ligne par article, à partir de la ligne 2 de la feuille « Stock initial ».",
        "Un fichier par site : le site se choisit à l'écran, au moment de l'import.",
        "code : obligatoire, le code d'un article déjà créé, une seule fois dans le fichier.",
        "quantité : un nombre, trois décimales au plus, avec un point (12.5) ;",
        "  une case vide vaut zéro et se compte à part dans le rapport de contrôle.",
        "Une ligne à zéro n'écrit rien. Les autres colonnes (nom…) sont ignorées.",
        "Le stock initial d'un site s'importe une seule fois, avant toute autre opération.",
    ):
        aide.append([ligne])
    aide.column_dimensions["A"].width = 90
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()
