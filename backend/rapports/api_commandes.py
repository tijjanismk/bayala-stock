"""Routes des rapports des commandes et des clients (A-6).

Chaque rapport utilise la même sélection pour la page JSON, l'Excel et le PDF
(`GET /rapports/<nom>`, `.xlsx`, `.pdf`). Chaque export vérifie son plafond. Aucun droit à part
(`docs/schema-donnees.md`) : session et périmètre ; un site demandé hors de la lecture
répond 403 (porte `site="site"`). Dates des filtres en `AAAA-MM-JJ` seulement (T207).
Période (T212, T213) : la date réelle de la commande ; sans période, les commandes
ouvertes de toute date pour le rapport des commandes, les 90 derniers jours pour les
rapports des clients.
"""

from datetime import date, datetime
from functools import partial
from typing import Literal

from django.http import Http404
from ninja import Query, Router, Schema

from comptes.portes import porte
from config.erreurs import Erreur
from config.pagination import Pagination, paginer
from documents.pdf import FICHIER_PDF, Format
from documents.rapports import exporter_rapport_excel, imprimer_rapport
from referentiels.models import Client

from .commandes import (
    COLONNES_CLIENT,
    COLONNES_CLIENTS,
    COLONNES_COMMANDES,
    ORDRE_CLIENT,
    ORDRE_CLIENTS,
    ORDRE_COMMANDES,
    QUANTITES,
    commandes_et_restes,
    rapport_client,
    rapport_clients,
    sous_totaux_des_commandes,
)
from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json
from .tri import Groupee, PageReglee, Sens, reglage

router = Router(tags=["rapports"])

MESSAGE_CLIENT_INCONNU = "Client inconnu."
ERREURS_CLIENT = {**ERREURS, 404: Erreur}

# Tri et regroupement (A-20) : les colonnes permises et les regroupements viennent des
# `Ordre` de `commandes.py` ; une valeur inconnue répond 422.
TriCommandes = Literal[tuple(ORDRE_COMMANDES.colonnes)]
GroupeCommandes = Literal[tuple(ORDRE_COMMANDES.groupes)]
TriClient = Literal[tuple(ORDRE_CLIENT.colonnes)]
TriClients = Literal[tuple(ORDRE_CLIENTS.colonnes)]


# Commandes et reste à livrer


class FiltresRapportCommandes(Periode):
    site: Id | None = None
    client: Id | None = None
    article: Id | None = None
    etat: Literal["ouvertes", "soldees", "toutes"] | None = None


class ReglagesCommandes(Schema):
    tri: TriCommandes | None = None
    sens: Sens | None = None
    groupe: GroupeCommandes | None = None


class ParametresCommandes(FiltresRapportCommandes, ReglagesCommandes):
    pass


class PageRapportCommandesFiltres(ParametresCommandes, Pagination):
    pass


class LigneCommandeRapport(Groupee):
    commande_id: int
    commande_numero: str  # « CMD-42 » (ADR 0018)
    commande_reference: str | None  # ADR 0019 : la pièce de l'autre logiciel, si saisie
    date_reelle: datetime
    magasin_id: int
    magasin_code: str
    magasin_nom: str
    client_id: int
    client_nom: str
    client_quartier: str
    article_id: int
    article_code: str
    article_nom: str
    unite: str
    site_id: int  # le site de la ligne : le magasin ou l'un de ses dépôts (ADR 0022)
    site_code: str
    site_nom: str
    commandee: str  # chaînes décimales (H15)
    livre: str  # net des reprises pour erreur (B12)
    annule: str
    retourne: str  # retours du client seulement
    reste: str
    soldee: bool
    sites_livraison: str  # codes des sites d'où la ligne est sortie, « MAG1, DEP1 » (A-13)


class PageCommandesRapport(PageReglee):
    depuis: date | None
    jusqua: date | None
    etat: str
    elements: list[LigneCommandeRapport]


def lignes_des_commandes(request, filtres: ParametresCommandes):
    """Sans période ni état, ou état « ouvertes » : les commandes ouvertes de toute date
    (T213) ; sinon la période demandée, ou les 90 derniers jours."""
    etat = filtres.etat
    sans_periode = filtres.depuis is None and filtres.jusqua is None
    if sans_periode and etat in (None, "ouvertes"):
        depuis, jusqua, etat = None, None, "ouvertes"
    else:
        depuis, jusqua = periode(filtres)
        etat = etat or "toutes"
    selection = {
        "site": filtres.site,
        "client": filtres.client,
        "article": filtres.article,
        "depuis": depuis,
        "jusqua": jusqua,
        "etat": etat,
    }
    requete = commandes_et_restes(
        request.user, tri=filtres.tri, sens=filtres.sens, groupe=filtres.groupe, **selection
    )
    totaux = None
    if filtres.groupe is not None:
        totaux = sous_totaux_des_commandes(request.user, groupe=filtres.groupe, **selection)
    return requete, depuis, jusqua, etat, totaux


@router.get(
    "/rapports/commandes",
    auth=porte(site="site"),
    response={200: PageCommandesRapport, **ERREURS},
    operation_id="rapport_commandes",
    summary="Commandes et reste à livrer, ligne par ligne : site, client, article, état, période",
)
def commandes(request, filtres: Query[PageRapportCommandesFiltres]):
    requete, depuis, jusqua, etat, totaux = lignes_des_commandes(request, filtres)
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, QUANTITES, ["date_reelle"]) for ligne in page["elements"]]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        "etat": etat,
        **reglage(ORDRE_COMMANDES, filtres.tri, filtres.sens, filtres.groupe),
        "sous_totaux": totaux,
        **page,
    }


@router.get(
    "/rapports/commandes.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_commandes_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def commandes_pdf(request, filtres: Query[ParametresCommandes], format: Format = "a4"):
    exporter = partial(imprimer_rapport, format=format, profil="commandes", filtres=filtres)
    return _commandes_export(request, filtres, exporter)


@router.get(
    "/rapports/commandes.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_commandes_xlsx",
    summary="Commandes et reste à livrer en fichier Excel (mêmes filtres, toutes les lignes)",
)
def commandes_xlsx(request, filtres: Query[ParametresCommandes]):
    """L'état se lit dans le nom du fichier, comme la période : « commandes_ouvertes_debut_au_…»
    sans filtre (T213)."""
    return _commandes_export(request, filtres, exporter_rapport_excel)


def _commandes_export(request, filtres, exporter):
    requete, depuis, jusqua, etat, totaux = lignes_des_commandes(request, filtres)
    etat_du_fichier = "terminees" if etat == "soldees" else etat
    return exporter(
        nom_de_fichier(f"commandes_{etat_du_fichier}", depuis, jusqua),
        "Commandes et reste à livrer",
        COLONNES_COMMANDES,
        requete,
        totaux,
        periode_appliquee=(depuis, jusqua),
        etat_applique=etat,
    )


# Rapport d'un client


class FiltresRapportClient(Periode):
    client: Id
    site: Id | None = None


class ReglagesClient(Schema):
    tri: TriClient | None = None
    sens: Sens | None = None


class ParametresClient(FiltresRapportClient, ReglagesClient):
    pass


class PageRapportClientFiltres(ParametresClient, Pagination):
    pass


class ClientRapport(Schema):
    id: int
    nom: str
    quartier: str


class LigneRapportClient(Schema):
    magasin_id: int
    magasin_code: str
    magasin_nom: str
    article_id: int
    article_code: str
    article_nom: str
    unite: str
    commandee: str
    livre: str
    annule: str
    retourne: str
    reste: str
    commandes: int


class PageRapportClient(PageReglee):
    client: ClientRapport
    depuis: date | None
    jusqua: date | None
    elements: list[LigneRapportClient]


def client_lu(client_id: int) -> Client:
    """Le client (global, H26), archivé ou non ; inconnu : 404."""
    client = Client.objects.filter(pk=client_id).only("nom", "quartier").first()
    if client is None:
        raise Http404(MESSAGE_CLIENT_INCONNU)
    return client


def lignes_du_client(request, filtres: ParametresClient):
    """Période et site jugés avant le client : un site hors de la lecture répond 403
    (`sites_lus`, dans `rapport_client`), que le client existe ou non."""
    depuis, jusqua = periode(filtres)
    requete = rapport_client(
        request.user,
        filtres.client,
        site=filtres.site,
        depuis=depuis,
        jusqua=jusqua,
        tri=filtres.tri,
        sens=filtres.sens,
    )
    return client_lu(filtres.client), requete, depuis, jusqua


@router.get(
    "/rapports/client",
    auth=porte(site="site"),
    response={200: PageRapportClient, **ERREURS_CLIENT},
    operation_id="rapport_client",
    summary="Rapport d'un client sur une période, par magasin et par article",
)
def client(request, filtres: Query[PageRapportClientFiltres]):
    client, requete, depuis, jusqua = lignes_du_client(request, filtres)
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, QUANTITES, []) for ligne in page["elements"]]
    return {
        "client": {"id": client.pk, "nom": client.nom, "quartier": client.quartier},
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ORDRE_CLIENT, filtres.tri, filtres.sens, None),
        **page,
    }


@router.get(
    "/rapports/client.pdf",
    auth=porte(site="site"),
    response=ERREURS_CLIENT,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_client_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def client_pdf(request, filtres: Query[ParametresClient], format: Format = "a4"):
    exporter = partial(imprimer_rapport, format=format, profil="client", filtres=filtres)
    return _client_export(request, filtres, exporter)


@router.get(
    "/rapports/client.xlsx",
    auth=porte(site="site"),
    response=ERREURS_CLIENT,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_client_xlsx",
    summary="Rapport d'un client en fichier Excel (mêmes filtres, toutes les lignes)",
)
def client_xlsx(request, filtres: Query[ParametresClient]):
    return _client_export(request, filtres, exporter_rapport_excel)


def _client_export(request, filtres, exporter):
    client, requete, depuis, jusqua = lignes_du_client(request, filtres)
    return exporter(
        nom_de_fichier(f"client_{client.pk}", depuis, jusqua),
        f"Client {client.nom}",
        COLONNES_CLIENT,
        requete,
        periode_appliquee=(depuis, jusqua),
    )


# Rapport global des clients


class FiltresRapportClients(Periode):
    site: Id | None = None


class ReglagesClients(Schema):
    tri: TriClients | None = None
    sens: Sens | None = None


class ParametresClients(FiltresRapportClients, ReglagesClients):
    pass


class PageRapportClientsFiltres(ParametresClients, Pagination):
    pass


class LigneRapportClients(Schema):
    client_id: int
    client_nom: str
    client_quartier: str
    magasins: str  # codes des magasins lus où le client a commandé (H26)
    commandes: int
    commandes_ouvertes: int
    lignes_a_livrer: int
    derniere_commande: datetime


class PageRapportClients(PageReglee):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneRapportClients]


def lignes_des_clients(request, filtres: ParametresClients):
    depuis, jusqua = periode(filtres)
    requete = rapport_clients(
        request.user,
        site=filtres.site,
        depuis=depuis,
        jusqua=jusqua,
        tri=filtres.tri,
        sens=filtres.sens,
    )
    return requete, depuis, jusqua


@router.get(
    "/rapports/clients",
    auth=porte(site="site"),
    response={200: PageRapportClients, **ERREURS},
    operation_id="rapport_clients",
    summary="Rapport global des clients : une ligne par client, avec ses magasins",
)
def clients(request, filtres: Query[PageRapportClientsFiltres]):
    requete, depuis, jusqua = lignes_des_clients(request, filtres)
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, [], ["derniere_commande"]) for ligne in page["elements"]]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ORDRE_CLIENTS, filtres.tri, filtres.sens, None),
        **page,
    }


@router.get(
    "/rapports/clients.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_clients_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def clients_pdf(request, filtres: Query[ParametresClients], format: Format = "a4"):
    exporter = partial(imprimer_rapport, format=format, profil="clients", filtres=filtres)
    return _clients_export(request, filtres, exporter)


@router.get(
    "/rapports/clients.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_clients_xlsx",
    summary="Rapport global des clients en fichier Excel (mêmes filtres, toutes les lignes)",
)
def clients_xlsx(request, filtres: Query[ParametresClients]):
    return _clients_export(request, filtres, exporter_rapport_excel)


def _clients_export(request, filtres, exporter):
    requete, depuis, jusqua = lignes_des_clients(request, filtres)
    return exporter(
        nom_de_fichier("clients", depuis, jusqua),
        "Clients",
        COLONNES_CLIENTS,
        requete,
        periode_appliquee=(depuis, jusqua),
    )
