"""Routes de la liste des retours (A-29).

Deux routes, une seule requête (`rapports/retours.py`) : `GET /rapports/retours` rend une page
JSON pour l'écran, `GET /rapports/retours.xlsx` le fichier Excel de toutes les lignes
(`rapports/export.py`, plafond T208). Aucun droit à part, comme les autres rapports : session
et périmètre ; un site ou un magasin demandé hors de la lecture répond 403 (porte
`site="site"`). Dates des filtres en `AAAA-MM-JJ` seulement (T207) ; sans période, les
90 derniers jours (T189). Tri par toute colonne du fichier (`tri`, `sens`), par défaut la
date réelle, du plus récent au plus ancien ; aucun regroupement.
"""

from datetime import date, datetime
from typing import Literal

from ninja import Field, Query, Router, Schema

from commandes.models import Retour
from comptes.portes import porte
from config.pagination import Pagination, paginer

from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .retours import COLONNES_RETOURS, ORDRE_RETOURS, liste_des_retours
from .tri import PageReglee, Sens, reglage

router = Router(tags=["rapports"])

TriRetours = Literal[tuple(ORDRE_RETOURS.colonnes)]
CauseRetour = Literal[tuple(Retour.Cause.values)]


class FiltresRetours(Periode):
    site: Id | None = None  # le site où la marchandise revient
    magasin: Id | None = None  # le magasin et ses entrepôts
    client: Id | None = None
    commande: str | None = Field(None, max_length=30)  # un morceau du numéro, « CMD-4 », « 42 »
    article: Id | None = None
    cause: CauseRetour | None = None
    auteur: Id | None = None


class ReglagesRetours(Schema):
    tri: TriRetours | None = None
    sens: Sens | None = None


class ParametresRetours(FiltresRetours, ReglagesRetours):
    pass


class PageRetoursFiltres(ParametresRetours, Pagination):
    pass


class LigneRetourRapport(Schema):
    operation_id: int  # l'écran ouvre la fiche `/operations/{id}` ; le retour a la même clé
    numero: str  # « RET-9 » (ADR 0018)
    date_reelle: datetime
    date_saisie: datetime
    client_id: int
    client_nom: str
    client_quartier: str  # jamais le téléphone (T215)
    commande_id: int
    commande_numero: str
    livraison_id: int
    livraison_numero: str
    site_id: int  # où la marchandise revient : le site de la livraison (H32)
    site_code: str
    site_nom: str
    articles: int
    quantite: str  # somme des lignes, chaîne décimale (H15)
    cause: CauseRetour
    cause_libelle: str
    motif: str
    auteur: str
    # ADR 0020 : « remplacé » ou rien, avec le remplaçant ; le corrigé dit ce qu'il remplace.
    document_etat: Literal["remplacé"] | None
    remplacant_operation_id: int | None
    remplacant_numero: str | None
    remplace_operation_id: int | None
    remplace_numero: str | None


class PageRapportRetours(PageReglee):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneRetourRapport]


def lignes_des_retours(request, filtres: ParametresRetours):
    depuis, jusqua = periode(filtres)
    requete = liste_des_retours(
        request.user,
        site=filtres.site,
        magasin=filtres.magasin,
        client=filtres.client,
        commande=filtres.commande,
        article=filtres.article,
        cause=filtres.cause,
        auteur=filtres.auteur,
        depuis=depuis,
        jusqua=jusqua,
        tri=filtres.tri,
        sens=filtres.sens,
    )
    return requete, depuis, jusqua


@router.get(
    "/rapports/retours",
    auth=porte(site="site"),
    response={200: PageRapportRetours, **ERREURS},
    operation_id="rapport_retours",
    summary=(
        "Retours, un par ligne : filtres période, site, magasin et ses entrepôts, client, "
        "commande, article, cause, auteur ; tri par colonne"
    ),
)
def retours(request, filtres: Query[PageRetoursFiltres]):
    requete, depuis, jusqua = lignes_des_retours(request, filtres)
    page = paginer(requete, filtres)
    page["elements"] = [
        en_json(ligne, ["quantite"], ["date_reelle", "date_saisie"]) for ligne in page["elements"]
    ]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ORDRE_RETOURS, filtres.tri, filtres.sens, None),
        **page,
    }


@router.get(
    "/rapports/retours.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_retours_xlsx",
    summary="Retours en fichier Excel (mêmes filtres et même tri, toutes les lignes)",
)
def retours_xlsx(request, filtres: Query[ParametresRetours]):
    requete, depuis, jusqua = lignes_des_retours(request, filtres)
    return telecharger(
        nom_de_fichier("retours", depuis, jusqua), "Retours", COLONNES_RETOURS, requete
    )
