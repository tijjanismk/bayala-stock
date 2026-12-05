"""A-15 : chaque réponse qui porte une commande ou une opération rend `numero` (ADR 0018).

Le numéro vient de `metier/numeros.py` ; les rapports le calculent en SQL depuis les mêmes
constantes (comparé ici nature par nature) ; écran et fichier Excel montrent le même ;
la liste des commandes se filtre par `CMD-42` ou `42`, dans le périmètre lu ; le schéma
n'a fait qu'ajouter des champs.
"""

import hashlib
import json
import uuid
from datetime import timedelta
from io import BytesIO

import pytest
from django.db.models import CharField, Value
from django.test import Client as Navigateur
from django.utils import timezone
from openpyxl import load_workbook

from commandes.livraisons import livrer
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise, Utilisateur
from config.api import api
from metier.numeros import PREFIXES, numero_commande, numero_operation
from rapports.commun import numero_d_operation, numero_de_commande
from referentiels.models import Article, Client, Site, Unite
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Nature
from stock.stock_initial import importer_stock_initial
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db


def connecte(utilisateur):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur


def poster(navigateur, chemin, corps):
    return navigateur.post(
        f"/api{chemin}",
        json.dumps(corps),
        content_type="application/json",
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )


def lire(navigateur, chemin, **params):
    reponse = navigateur.get(f"/api{chemin}", params)
    assert reponse.status_code == 200, reponse.content
    return reponse.json()


@pytest.fixture
def monde():
    """Un document de chaque sorte, sur un magasin et son dépôt, ces jours-ci."""
    maintenant = timezone.now()

    def moment(rang):
        return maintenant - timedelta(hours=10 - rang)

    magasin = Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")
    depot = Site.objects.create(code="DEP1", nom="Dépôt 1", nature="depot", magasin=magasin)
    sac, _ = Unite.objects.get_or_create(nom="sac")
    riz = Article.objects.create(code="RIZ", nom="Riz 50 kg", unite=sac)
    client = Client.objects.create(nom="Kiosque Coulibaly", telephone="76000000", quartier="Badala")
    chef = Utilisateur.objects.create_superuser(username="chef")
    commun = {"maintenant": maintenant}
    initial = importer_stock_initial(
        chef,
        site=magasin,
        date_reelle=moment(0),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "100")],
        nom_fichier="ouverture.xlsx",
        empreinte=hashlib.sha256(b"MAG1").hexdigest(),
        **commun,
    ).operation
    entree = saisir_entree(
        chef,
        site=magasin,
        date_reelle=moment(1),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "10")],
        **commun,
    ).operation
    correction = corriger_stock(
        chef,
        site=magasin,
        date_reelle=moment(2),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "-1")],
        motif="Casse",
        **commun,
    ).operation
    commande = creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=moment(3),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=riz.pk, quantite="10")],
        **commun,
    ).commande
    livraison = livrer(
        chef,
        commande,
        site=magasin,
        date_reelle=moment(4),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "4")],
        **commun,
    ).livraison
    envoi = envoyer_transfert(
        chef,
        site=magasin,
        site_destination=depot,
        date_reelle=moment(5),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "3")],
        **commun,
    ).operation
    reception = recevoir_transfert(
        chef,
        transfert=envoi.pk,
        site=depot,
        date_reelle=moment(6),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "2")],
        motif="Un sac déchiré",
        **commun,
    ).operation
    return {
        "magasin": magasin,
        "depot": depot,
        "riz": riz,
        "chef": chef,
        "navigateur": connecte(chef),
        "commande": commande,
        "livraison": livraison,
        "operations": {
            Nature.STOCK_INITIAL: initial,
            Nature.ENTREE: entree,
            Nature.CORRECTION: correction,
            Nature.LIVRAISON: livraison.operation,
            Nature.ENVOI: envoi,
            Nature.RECEPTION: reception,
        },
    }


# Une seule règle : SQL et Python rendent le même numéro


@pytest.mark.parametrize("nature", Nature.values)
def test_le_numero_sql_d_une_operation_est_celui_de_la_regle(nature):
    site = Site.objects.create(code="S1", nom="Site", nature="magasin")
    lu = (
        Site.objects.filter(pk=site.pk)
        .annotate(nat=Value(nature, CharField()))
        .annotate(numero=numero_d_operation("nat", "pk"))
        .values_list("numero", flat=True)
        .get()
    )
    assert lu == numero_operation(nature, site.pk)


def test_le_numero_sql_d_une_commande_est_celui_de_la_regle():
    site = Site.objects.create(code="S1", nom="Site", nature="magasin")
    lu = Site.objects.filter(pk=site.pk).annotate(numero=numero_de_commande("pk"))
    assert lu.values_list("numero", flat=True).get() == numero_commande(site.pk)


def test_sans_operation_le_numero_sql_est_nul_et_non_un_prefixe_seul():
    Site.objects.create(code="S1", nom="Site", nature="magasin")
    lu = Site.objects.annotate(nat=Value(Nature.RECEPTION, CharField())).annotate(
        numero=numero_d_operation("nat", "magasin")  # `magasin` est vide sur un magasin
    )
    assert lu.values_list("numero", flat=True).get() is None


# Chaque sorte de document rend son préfixe


def test_chaque_operation_lue_rend_son_numero(monde):
    for nature, operation in monde["operations"].items():
        corps = lire(monde["navigateur"], f"/operations/{operation.pk}")
        assert corps["numero"] == f"{PREFIXES[nature]}-{operation.pk}", nature


def test_une_livraison_lue_rend_aussi_le_numero_de_sa_commande(monde):
    corps = lire(monde["navigateur"], f"/operations/{monde['livraison'].pk}")
    assert corps["commande_numero"] == f"CMD-{monde['commande'].pk}"
    entree = monde["operations"][Nature.ENTREE]
    assert lire(monde["navigateur"], f"/operations/{entree.pk}")["commande_numero"] is None


def test_une_commande_rend_son_numero_en_liste_et_en_detail(monde):
    attendu = f"CMD-{monde['commande'].pk}"
    assert lire(monde["navigateur"], "/commandes")["elements"][0]["numero"] == attendu
    assert lire(monde["navigateur"], f"/commandes/{monde['commande'].pk}")["numero"] == attendu


def test_livraison_annulation_et_retour_rendent_leur_numero(monde):
    navigateur, commande, riz = monde["navigateur"], monde["commande"], monde["riz"]
    ligne = [{"article": riz.pk, "quantite": "1"}]
    cmd = f"CMD-{commande.pk}"

    livree = poster(
        navigateur,
        f"/commandes/{commande.pk}/livraisons",
        {"site": monde["magasin"].pk, "lignes": ligne},
    )
    assert livree.status_code == 201, livree.content
    livraison = livree.json()
    assert (livraison["numero"], livraison["commande_numero"]) == (f"LIV-{livraison['id']}", cmd)

    retour = poster(
        navigateur,
        f"/livraisons/{livraison['id']}/retours",
        {"site": monde["magasin"].pk, "cause": "client", "motif": "Abîmé", "lignes": ligne},
    ).json()
    assert retour["numero"] == f"RET-{retour['id']}"
    assert (retour["livraison_numero"], retour["commande_numero"]) == (livraison["numero"], cmd)

    annulee = poster(
        navigateur,
        f"/commandes/{commande.pk}/annulations",
        {"cause": "client", "motif": "N'en veut plus", "toute_la_commande": True},
    )
    assert annulee.status_code == 201, annulee.content
    annulation = annulee.json()
    assert (annulation["numero"], annulation["commande_numero"]) == (
        f"ANN-{annulation['id']}",
        cmd,
    )
    for nature, cle in ((Nature.RETOUR, retour["id"]), (Nature.ANNULATION, annulation["id"])):
        assert lire(navigateur, f"/operations/{cle}")["numero"] == numero_operation(nature, cle)

    livraisons = lire(navigateur, f"/commandes/{commande.pk}/livraisons")["elements"]
    assert {x["numero"] for x in livraisons} == {
        f"LIV-{monde['livraison'].pk}",
        livraison["numero"],
    }
    assert {x["commande_numero"] for x in livraisons} == {cmd}


def test_un_transfert_rend_le_numero_de_l_envoi_et_celui_de_la_reception(monde):
    envoi = monde["operations"][Nature.ENVOI]
    reception = monde["operations"][Nature.RECEPTION]
    detail = lire(monde["navigateur"], f"/transferts/{envoi.pk}")
    assert detail["numero"] == f"ENV-{envoi.pk}"
    assert detail["reception_numero"] == detail["reception"]["numero"] == f"REC-{reception.pk}"
    resume = lire(monde["navigateur"], "/transferts", etat="tous")["elements"][0]
    assert (resume["numero"], resume["reception_numero"]) == (
        detail["numero"],
        f"REC-{reception.pk}",
    )


def test_un_envoi_en_cours_n_a_pas_de_numero_de_reception(monde):
    envoi = envoyer_transfert(
        monde["chef"],
        site=monde["magasin"],
        site_destination=monde["depot"],
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(monde["riz"].pk, "1")],
    ).operation
    detail = lire(monde["navigateur"], f"/transferts/{envoi.pk}")
    assert (detail["numero"], detail["reception_numero"]) == (f"ENV-{envoi.pk}", None)


def test_la_fiche_d_un_article_rend_le_numero_de_chaque_ligne(monde):
    fiche = lire(monde["navigateur"], f"/stock/articles/{monde['riz'].pk}")["elements"]
    assert fiche
    for ligne in fiche:
        assert ligne["numero"] == numero_operation(ligne["nature"], ligne["operation_id"])


# Rapports : le même numéro à l'écran et dans le fichier


def colonne_numero(navigateur, chemin):
    reponse = navigateur.get(f"/api{chemin}")
    assert reponse.status_code == 200, reponse.content
    lignes = list(load_workbook(BytesIO(reponse.content)).active.iter_rows(values_only=True))
    rang = lignes[0].index("Numéro")
    return [ligne[rang] for ligne in lignes[1:]]


def test_le_journal_et_son_fichier_montrent_le_meme_numero(monde):
    navigateur = monde["navigateur"]
    elements = lire(navigateur, "/rapports/mouvements", par_page=200)["elements"]
    assert {e["nature"] for e in elements} == set(monde["operations"])
    for e in elements:
        assert e["numero"] == numero_operation(e["nature"], e["operation_id"])
    assert colonne_numero(navigateur, "/rapports/mouvements.xlsx") == [
        e["numero"] for e in elements
    ]
    corrections = lire(navigateur, "/rapports/corrections")["elements"]
    assert [e["numero"] for e in corrections] == [
        f"COR-{monde['operations'][Nature.CORRECTION].pk}"
    ]
    assert colonne_numero(navigateur, "/rapports/corrections.xlsx") == [
        e["numero"] for e in corrections
    ]


def test_le_rapport_des_commandes_et_son_fichier_montrent_le_meme_numero(monde):
    navigateur = monde["navigateur"]
    elements = lire(navigateur, "/rapports/commandes")["elements"]
    assert [e["commande_numero"] for e in elements] == [f"CMD-{monde['commande'].pk}"]
    assert colonne_numero(navigateur, "/rapports/commandes.xlsx") == [
        e["commande_numero"] for e in elements
    ]


# Recherche d'une commande par son numéro


@pytest.mark.parametrize("texte", ["CMD-{}", "{}", "cmd-{}"])
def test_une_commande_se_trouve_par_son_numero_avec_ou_sans_prefixe(monde, texte):
    commande = monde["commande"]
    creer_commande(  # une autre commande, que le filtre écarte
        monde["chef"],
        client=commande.client,
        magasin=monde["magasin"],
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=monde["riz"].pk, quantite="1")],
    )
    corps = lire(monde["navigateur"], "/commandes", numero=texte.format(commande.pk))
    assert [e["id"] for e in corps["elements"]] == [commande.pk]
    assert corps["total"] == 1


@pytest.mark.parametrize("texte", ["LIV-1", "abc", "CMD-", "1" * 19])
def test_un_numero_de_commande_mal_forme_rend_422(monde, texte):
    reponse = monde["navigateur"].get("/api/commandes", {"numero": texte})
    assert reponse.status_code == 422
    assert reponse.json()["detail"] == "Numéro de commande invalide."


def test_un_numero_inconnu_rend_une_liste_vide(monde):
    corps = lire(monde["navigateur"], "/commandes", numero=f"CMD-{monde['commande'].pk + 1000}")
    assert (corps["elements"], corps["total"]) == ([], 0)


def test_la_commande_d_un_magasin_non_lu_ne_se_trouve_pas_par_son_numero(monde):
    autre = Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")
    vendeur = Utilisateur.objects.create_user(username="vendeur")
    SiteAutorise.objects.create(utilisateur=vendeur, site=autre)
    corps = lire(connecte(vendeur), "/commandes", numero=f"CMD-{monde['commande'].pk}")
    assert (corps["elements"], corps["total"]) == ([], 0)


# Le schéma n'a fait qu'ajouter

# Propriétés de chaque schéma de sortie touché, avant A-15 (main au commit d2a61b8).
AVANT_A15 = {
    "CommandeResume": "client_id client_nom date_reelle date_saisie figee_le id magasin_code "
    "magasin_id magasin_nom soldee_le",
    "LivraisonSortie": "commande_id date_reelle id lignes operation_id site_code site_id site_nom",
    "AnnulationSortie": "cause commande_id date_reelle id lignes motif operation_id",
    "LivraisonDetail": "auteur commande_id date_reelle id lignes operation_id site_code site_id "
    "site_nom",
    "RetourSortie": "cause commande_id date_reelle id lignes livraison_id motif operation_id "
    "site_id",
    "OperationSortie": "auteur client_id client_nom client_quartier commande_id date_reelle "
    "date_saisie id lignes motif nature reference site_code site_id site_nom",
    "LigneDeFiche": "auteur autre_site_code autre_site_id autre_site_nom client_id client_nom "
    "client_quartier date_reelle date_saisie en_transit motif mouvement_id nature operation_id "
    "quantite reference site_code site_id site_nom stock_apres",
    "TransfertResume": "articles auteur date_reelle date_saisie destination_code destination_id "
    "destination_nom etat id origine_code origine_id origine_nom reception_id retour_expediteur",
    "ReceptionSortie": "auteur date_reelle date_saisie id motif site_code site_id site_nom",
    "LigneJournal": "article_code article_id article_nom auteur date_reelle date_saisie "
    "en_transit motif mouvement_id nature nature_libelle operation_id quantite reference "
    "site_code site_id site_nom",
    "LigneCommandeRapport": "annule article_code article_id article_nom client_id client_nom "
    "client_quartier commande_id commandee date_reelle livre magasin_code magasin_id "
    "magasin_nom reste retourne sites_livraison soldee unite",
}
AJOUTS = {
    "CommandeResume": {
        "numero",
        "reference",  # A-17 (ADR 0019)
        # A-31 : la liste à livrer ; la fiche et la création ne les portent pas
        "client_quartier",
        "nombre_lignes",
        "lignes_a_livrer",
        "livraison_commencee",
    },
    "LivraisonSortie": {"numero", "commande_numero"},
    "AnnulationSortie": {"numero", "commande_numero"},
    "LivraisonDetail": {"numero", "commande_numero"},
    "RetourSortie": {"numero", "livraison_numero", "commande_numero"},
    "OperationSortie": {"numero", "commande_numero"},
    "LigneDeFiche": {"numero"},
    "TransfertResume": {"numero", "reception_numero"},
    "ReceptionSortie": {"numero"},
    "LigneJournal": {
        "numero",
        # A-26 : document d'origine, remplacé, saisie après coup
        "commande_id",
        "commande_numero",
        "client_id",
        "client_nom",
        "deplacement_id",
        "deplacement_numero",
        "origine_code",
        "origine_nom",
        "destination_code",
        "destination_nom",
        "annule_operation_id",
        "annule_numero",
        "document_etat",
        "remplacant_operation_id",
        "remplacant_numero",
        "saisi_apres_coup",
        # A-27 : entrée, sortie, stock après
        "entree",
        "sortie",
        "stock_apres",
    },
    "LigneCommandeRapport": {  # A-17 : référence ; A-19 : le site de la ligne (ADR 0022)
        "commande_numero",
        "commande_reference",
        "site_id",
        "site_code",
        "site_nom",
    },
}
# A-20 : une ligne de rapport regroupé porte sa clé de groupe ; facultatifs, rien d'avant ne casse.
FACULTATIFS_A20 = {"groupe", "groupe_libelle"}
AVEC_GROUPE = {"LigneJournal", "LigneCommandeRapport"}  # transit et écarts : retirés (A-23)
# A-18 : « remplace » et « remplacé par » (ADR 0020), facultatifs : rien d'avant ne casse (T922).
LIENS_A18 = {"remplace_id", "remplace_numero", "remplacee_par_id", "remplacee_par_numero"}
FACULTATIFS_A18 = {
    "OperationSortie": LIENS_A18,
    "LivraisonSortie": LIENS_A18,
    "AnnulationSortie": LIENS_A18,
    "LivraisonDetail": LIENS_A18,
    "RetourSortie": LIENS_A18,
    "LigneJournal": {"remplace_operation_id", "remplace_numero"},
    # A-21 : la fiche article et les transferts disent aussi leurs liens (T943, T944).
    "LigneDeFiche": LIENS_A18,
    "TransfertResume": LIENS_A18,
}
# A-28 : les retours vivants d'une livraison, l'id du document d'une opération ; facultatifs.
FACULTATIFS_A28 = {"LivraisonDetail": {"retours"}, "OperationSortie": {"document_id"}}


@pytest.mark.parametrize("nom", sorted(AVANT_A15))
def test_le_schema_n_a_fait_qu_ajouter(nom):
    schemas = api.get_openapi_schema()["components"]["schemas"]
    avant = set(AVANT_A15[nom].split())
    facultatifs = FACULTATIFS_A20 if nom in AVEC_GROUPE else set()
    facultatifs = facultatifs | FACULTATIFS_A18.get(nom, set()) | FACULTATIFS_A28.get(nom, set())
    assert set(schemas[nom]["properties"]) == avant | AJOUTS[nom] | facultatifs
    assert not facultatifs & set(schemas[nom].get("required", []))
    # Les champs de toujours gardent leur obligation ; les numéros sont toujours écrits.
    requis = set(schemas[nom].get("required", []))
    assert AJOUTS[nom] <= requis
