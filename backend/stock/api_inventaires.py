"""Routes de l'inventaire d'un site (ADR 0025, A-24 ; écrans : ADR 0026, E-33).

Ouvrir, lire, lister (par site, par état), compter ou recompter une ligne, valider, clore. Les
routes ne jugent rien : les services de `stock/inventaires.py` jugent, `config/erreurs.py`
traduit leurs refus (T177).
- Lecture : par le site de l'inventaire (ADR 0009) ; un inventaire d'ailleurs répond comme un
  inconnu (404, T183), avant tout autre contrôle, écritures comprises.
- Ouvrir et valider exigent la clé `Idempotency-Key` (ADR 0007, T872) ; compter et clore n'en
  ont pas (recompter remplace ; une seconde clôture est refusée).
- Valider : 200 et le détail, avec les lignes validées et les lignes à recompter refusées une
  à une (T873) ; toutes à recompter : 422, lignes dites.
Aucun rapport d'inventaire (ADR 0025) ; les écrans sont venus avec l'ADR 0026 (E-33).
"""

from datetime import datetime
from typing import Any, Literal

from django.db.models import Count, Q
from django.http import Http404
from ninja import Query, Router, Schema, Status
from pydantic import StrictInt, StrictStr

from comptes.perimetre import SiteNonAutorise, sites_en_lecture
from comptes.portes import OBJET, PERIMETRE, porte
from config.erreurs import Erreur
from config.idempotence import lire_cle
from config.pagination import Page, Pagination
from documents.fiches import inventaire_pdf
from documents.pdf import FICHIER_PDF, Format
from metier.inventaires import etat_de_ligne
from metier.numeros import numero_operation

from .api import DateReelle, Saisie, quantite
from .inventaires import (
    DROIT_SAISIR,
    DROIT_VALIDER,
    INVENTAIRE_INCONNU,
    clore_inventaire,
    compter_ligne,
    etats_des_articles,
    inventaires_lisibles,
    ligne_a_recompter,
    ouvrir_inventaire,
    valider_inventaire,
)
from .models import Inventaire, Nature

router = Router(tags=["inventaires"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
ERREURS_OBJET = {404: Erreur, **ERREURS}
ERREURS_ECRITURE = {400: Erreur, 409: Erreur, **ERREURS_OBJET}


class Ouverture(Saisie):
    site: StrictInt


class Comptage(Saisie):
    article: StrictInt
    quantite: StrictStr  # « 12.5 », zéro permis ; un nombre JSON est refusé (T185)
    compte_le: DateReelle = None  # absente : l'instant du relevé (T841)


class InventaireResume(Schema):
    id: int
    numero: str  # « CPT-3 » (T871)
    etat: Literal["ouvert", "clos"]
    site_id: int
    site_code: str
    site_nom: str
    auteur: str
    ouvert_le: datetime
    clos_par: str | None
    clos_le: datetime | None
    articles: int  # articles comptés
    articles_valides: int


class LigneInventaireSortie(Schema):
    id: int
    article_id: int
    code: str
    nom: str
    unite: str
    quantite_comptee: str
    stock_lu: str
    ecart: str  # compté − lu
    etat: Literal["a_valider", "a_recompter", "validee"]
    compte_le: datetime
    saisi_le: datetime  # relevé du stock lu
    auteur: str
    valide_par: str | None
    valide_le: datetime | None
    operation_id: int | None
    operation_numero: str | None  # « INV-42 »


class InventaireDetail(InventaireResume):
    lignes: list[LigneInventaireSortie]


class InventaireValide(InventaireDetail):
    operation_id: int | None  # l'opération écrite par cette validation, sans écart : aucune
    operation_numero: str | None
    validees: list[int]  # lignes validées par cette validation
    refusees: list[dict[str, Any]]  # lignes à recompter, forme des refus de ligne (T74)
    deja_enregistree: bool


class PageInventaires(Page):
    elements: list[InventaireResume]


class FiltresInventaires(Pagination):
    site: int | None = None
    etat: Literal["ouvert", "clos", "tous"] = "tous"


def lisibles(utilisateur):
    """Inventaires des sites lus (ADR 0009), avec ce que rend la route."""
    return (
        inventaires_lisibles(utilisateur)
        .select_related("site", "auteur", "clos_par")
        .annotate(
            nombre_lignes=Count("lignes"),
            nombre_validees=Count("lignes", filter=Q(lignes__valide_le__isnull=False)),
        )
    )


def inventaire_lu(utilisateur, inventaire_id: int) -> Inventaire:
    inventaire = lisibles(utilisateur).filter(pk=inventaire_id).first()
    if inventaire is None:
        raise Http404(INVENTAIRE_INCONNU)
    return inventaire


def resumer(inventaire: Inventaire) -> dict:
    return {
        "id": inventaire.pk,
        "numero": inventaire.numero,
        "etat": inventaire.etat,
        "site_id": inventaire.site_id,
        "site_code": inventaire.site.code,
        "site_nom": inventaire.site.nom,
        "auteur": inventaire.auteur.username,
        "ouvert_le": inventaire.ouvert_le,
        "clos_par": inventaire.clos_par.username if inventaire.clos_par else None,
        "clos_le": inventaire.clos_le,
        "articles": inventaire.nombre_lignes,  # annotés par `lisibles`
        "articles_valides": inventaire.nombre_validees,
    }


def detailler(utilisateur, inventaire_id: int) -> dict:
    inventaire = inventaire_lu(utilisateur, inventaire_id)
    lignes = list(
        inventaire.lignes.select_related("article", "auteur", "valide_par").order_by("id")
    )
    en_attente = {ligne.article_id for ligne in lignes if not ligne.validee}
    etats = etats_des_articles(inventaire.site_id, en_attente) if en_attente else {}
    sortie = resumer(inventaire)
    sortie["lignes"] = [
        {
            "id": ligne.pk,
            "article_id": ligne.article_id,
            "code": ligne.article.code,
            "nom": ligne.article.nom,
            "unite": ligne.article.unite_id,  # le nom de l'unité (`to_field="nom"`)
            "quantite_comptee": quantite(ligne.quantite_comptee),
            "stock_lu": quantite(ligne.stock_lu),
            "ecart": quantite(ligne.quantite_comptee - ligne.stock_lu),
            "etat": etat_de_ligne(
                ligne.validee,
                not ligne.validee and ligne_a_recompter(ligne, etats[ligne.article_id]),
            ),
            "compte_le": ligne.compte_le,
            "saisi_le": ligne.saisi_le,
            "auteur": ligne.auteur.username,
            "valide_par": ligne.valide_par.username if ligne.valide_par else None,
            "valide_le": ligne.valide_le,
            "operation_id": ligne.operation_id,
            "operation_numero": numero_operation(Nature.INVENTAIRE, ligne.operation_id)
            if ligne.operation_id
            else None,
        }
        for ligne in lignes
    ]
    return sortie


@router.get(
    "/inventaires",
    auth=porte(site=PERIMETRE),
    response={200: PageInventaires, **ERREURS},
    operation_id="lister_inventaires",
    summary="Inventaires des sites lus, filtrés par site et par état, récents d'abord",
)
def lister_inventaires(request, filtres: Query[FiltresInventaires]):
    requete = lisibles(request.user)
    if filtres.site is not None:
        if not sites_en_lecture(request.user).filter(pk=filtres.site).exists():
            raise SiteNonAutorise()
        requete = requete.filter(site_id=filtres.site)
    if filtres.etat != "tous":
        requete = requete.filter(etat=filtres.etat)
    requete = requete.order_by("-ouvert_le", "-pk")
    debut = (filtres.page - 1) * filtres.par_page
    page = list(requete[debut : debut + filtres.par_page])
    return {"elements": [resumer(i) for i in page], "total": requete.count()}


@router.post(
    "/inventaires",
    auth=porte(DROIT_SAISIR, site="site"),
    response={201: InventaireDetail, **ERREURS_ECRITURE},
    operation_id="ouvrir_inventaire",
    summary="Ouvre un inventaire sur un site, sans stock ; en-tête Idempotency-Key obligatoire",
)
def ouvrir(request, saisie: Ouverture):
    cle = lire_cle(request)
    resultat = ouvrir_inventaire(request.user, site=saisie.site, cle=cle)
    return Status(201, detailler(request.user, resultat.inventaire.pk))


@router.get(
    "/inventaires/{inventaire_id}.pdf",
    auth=porte(site=OBJET),
    response=ERREURS_OBJET,
    openapi_extra=FICHIER_PDF,
    operation_id="fiche_inventaire_pdf",
    summary="Fiche d'inventaire en PDF, en A4 ou en A5",
)
def fiche_inventaire_pdf(request, inventaire_id: int, format: Format = "a4"):
    return inventaire_pdf(detailler(request.user, inventaire_id), format)


@router.get(
    "/inventaires/{inventaire_id}",
    auth=porte(site=OBJET),
    response={200: InventaireDetail, **ERREURS_OBJET},
    operation_id="lire_inventaire",
    summary="Un inventaire et ses lignes : compté, stock lu, écart, état (dont « à recompter »)",
)
def lire_inventaire(request, inventaire_id: int):
    return detailler(request.user, inventaire_id)


@router.post(
    "/inventaires/{inventaire_id}/lignes",
    auth=porte(DROIT_SAISIR, site=OBJET),
    response={200: InventaireDetail, **ERREURS_OBJET},
    operation_id="compter_ligne_inventaire",
    summary="Compte un article de l'inventaire, ou le recompte tant que sa ligne n'est pas validée",
)
def compter(request, inventaire_id: int, saisie: Comptage):
    inventaire_lu(request.user, inventaire_id)  # 404 avant tout jugement (T183)
    compter_ligne(
        request.user,
        inventaire_id,
        article=saisie.article,
        quantite=saisie.quantite,
        compte_le=saisie.compte_le,
    )
    return detailler(request.user, inventaire_id)


@router.post(
    "/inventaires/{inventaire_id}/validation",
    auth=porte(DROIT_VALIDER, site=OBJET),
    response={200: InventaireValide, **ERREURS_ECRITURE},
    operation_id="valider_inventaire",
    summary="Valide les lignes comptées : écrit leurs écarts ; les lignes à recompter sont "
    "refusées une à une ; Idempotency-Key",
)
def valider(request, inventaire_id: int):
    cle = lire_cle(request)
    inventaire_lu(request.user, inventaire_id)
    resultat = valider_inventaire(request.user, inventaire_id, cle=cle)
    sortie = detailler(request.user, inventaire_id)
    operation = resultat.operation
    sortie["operation_id"] = operation.pk if operation is not None else None
    sortie["operation_numero"] = (
        numero_operation(Nature.INVENTAIRE, operation.pk) if operation is not None else None
    )
    sortie["validees"] = resultat.validees
    sortie["refusees"] = resultat.refusees
    sortie["deja_enregistree"] = resultat.deja_enregistree
    return sortie


@router.post(
    "/inventaires/{inventaire_id}/cloture",
    auth=porte(DROIT_VALIDER, site=OBJET),
    response={200: InventaireDetail, **ERREURS_OBJET},
    operation_id="clore_inventaire",
    summary="Clôt un inventaire : il ne change plus ; ses lignes non validées sont gardées",
)
def clore(request, inventaire_id: int):
    inventaire_lu(request.user, inventaire_id)
    clore_inventaire(request.user, inventaire_id)
    return detailler(request.user, inventaire_id)
