"""A-29 : liste des retours, `GET /rapports/retours` et `GET /rapports/retours.xlsx`.

Critères de la ligne A-29 : un gestionnaire ne lit que les retours de ses sites, le chef tous ;
chaque tri et chaque filtre ; période par défaut ; un retour remplacé est rendu marqué, avec son
remplaçant, sa contre-passation absente ; Excel et écran : mêmes lignes, même ordre ; pages.
La porte des deux routes est jugée par le balayage (`tests/balayage.py`).

Scénario de septembre 2026, à Bamako (créé dans cet ordre, pour que le numéro ne suive pas la
date) :
- R2, le 10, par « adjoint » : C1 (MAG1, Boutique Koné), 5 riz repris pour erreur de saisie,
  remplacé ensuite par R2b, 4 riz, même date, par « chef » ;
- R1, le 4 : C1, 2 riz et 1 sucre rendus par le client, remis à MAG1 ;
- R3, le 7 : C2 (MAG1, Aminata Traoré), livrée depuis DEP1, 3 riz remis à DEP1 ;
- R4, le 9 : C3 (MAG2, Boutique Koné), 1 riz remis à MAG2.
Chaque valeur attendue est écrite à la main.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.utils import timezone
from gestes_rapports import (
    a,
    commande,
    feuille_de,
    json_de,
    lire,
    livraison,
    retour,
    stock_initial,
    toutes_les_pages,
)

from commandes.remplacement import remplacer_retour
from commandes.retours import recevoir_retour
from comptes.models import SiteAutorise, Utilisateur
from metier.dates import FUSEAU
from rapports.retours import COLONNES_RETOURS, ORDRE_RETOURS
from referentiels.models import Article, Client, Site
from stock.models import Nature, Operation

pytestmark = pytest.mark.django_db

SEPTEMBRE = "depuis=2026-09-01&jusqua=2026-09-30"
TELEPHONE = "76001122"


def compte(*sites):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    return Utilisateur.objects.get(pk=u.pk)


@dataclass
class Scenario:
    chef: Utilisateur
    adjoint: Utilisateur
    mag1: Site
    dep1: Site
    mag2: Site
    riz: Article
    sucre: Article
    huile: Article
    kone: Client
    traore: Client
    c1: object
    c2: object
    c3: object
    l1: object
    l2: object
    l3: object
    r1: Operation
    r2: Operation
    r2b: Operation
    r3: Operation
    r4: Operation
    contre_passation: Operation


@pytest.fixture
def s():
    chef = Utilisateur.objects.create_superuser(username="chef")
    adjoint = Utilisateur.objects.create_superuser(username="adjoint")
    mag1 = Site.objects.create(code="MAG1", nom="Magasin 1", nature=Site.Nature.MAGASIN)
    dep1 = Site.objects.create(
        code="DEP1", nom="Entrepôt 1", nature=Site.Nature.DEPOT, magasin=mag1
    )
    mag2 = Site.objects.create(code="MAG2", nom="Magasin 2", nature=Site.Nature.MAGASIN)
    riz = Article.objects.create(code="RIZ", nom="Riz 50 kg")
    sucre = Article.objects.create(code="SUC", nom="Sucre 1 kg")
    huile = Article.objects.create(code="HUI", nom="Huile 5 l")
    kone = Client.objects.create(nom="Boutique Koné", telephone=TELEPHONE, quartier="Médina Coura")
    traore = Client.objects.create(nom="Aminata Traoré", telephone="66001100", quartier="Bagadadji")
    stock_initial(chef, mag1, a(1), (riz, "100"), (sucre, "50"), (huile, "30"))
    stock_initial(chef, dep1, a(1), (riz, "50"))
    stock_initial(chef, mag2, a(1), (riz, "40"))

    c1 = commande(chef, kone, mag1, a(2), (riz, "20", mag1), (sucre, "10", mag1))
    l1 = livraison(chef, c1, mag1, a(3), (riz, "20"), (sucre, "10"))
    c2 = commande(chef, traore, mag1, a(5), (riz, "12", dep1))
    l2 = livraison(chef, c2, dep1, a(6), (riz, "12"))
    c3 = commande(chef, kone, mag2, a(8), (riz, "10", mag2))
    l3 = livraison(chef, c3, mag2, a(8, 11), (riz, "10"))

    r2 = recevoir_retour(
        adjoint,
        l1,
        site=mag1,
        date_reelle=a(10),
        cle=uuid.uuid4(),
        cause="erreur_saisie",
        motif="Erreur de saisie",
        lignes=[(riz.pk, "5")],
        maintenant=a(10, 11),
    ).retour.operation
    r1 = retour(chef, l1, mag1, a(4), (riz, "2"), (sucre, "1"), motif="Sac déchiré").operation
    r3 = retour(chef, l2, dep1, a(7), (riz, "3"), motif="Sacs mouillés").operation
    r4 = retour(chef, l3, mag2, a(9), (riz, "1"), motif="Sac déchiré").operation
    remplacement = remplacer_retour(
        chef, original=r2, cle=uuid.uuid4(), motif="Quatre et non cinq", lignes=[(riz.pk, "4")]
    )
    return Scenario(
        chef=chef,
        adjoint=adjoint,
        mag1=mag1,
        dep1=dep1,
        mag2=mag2,
        riz=riz,
        sucre=sucre,
        huile=huile,
        kone=kone,
        traore=traore,
        c1=c1,
        c2=c2,
        c3=c3,
        l1=l1,
        l2=l2,
        l3=l3,
        r1=r1,
        r2=r2,
        r2b=remplacement.corrige,
        r3=r3,
        r4=r4,
        contre_passation=remplacement.contre_passation,
    )


def ids(utilisateur, filtres=""):
    """Les `operation_id` de toutes les lignes, dans l'ordre rendu."""
    elements, _ = toutes_les_pages(utilisateur, f"/rapports/retours?{SEPTEMBRE}&{filtres}", 50)
    return [e["operation_id"] for e in elements]


def attendus(s, *noms):
    return [getattr(s, nom).pk for nom in noms]


# Une ligne rendue


def test_une_ligne_dit_tout_ce_que_l_ecran_montre(s):
    corps = json_de(s.chef, f"/rapports/retours?{SEPTEMBRE}&tri=numero")
    (ligne,) = [e for e in corps["elements"] if e["operation_id"] == s.r1.pk]
    assert ligne == {
        "operation_id": s.r1.pk,
        "numero": f"RET-{s.r1.pk}",
        "date_reelle": "2026-09-04T10:00:00Z",
        "date_saisie": ligne["date_saisie"],  # l'heure de l'écriture, jugée ci-dessous
        "client_id": s.kone.pk,
        "client_nom": "Boutique Koné",
        "client_quartier": "Médina Coura",
        "commande_id": s.c1.pk,
        "commande_numero": f"CMD-{s.c1.pk}",
        "livraison_id": s.l1.pk,
        "livraison_numero": f"LIV-{s.l1.pk}",
        "site_id": s.mag1.pk,
        "site_code": "MAG1",
        "site_nom": "Magasin 1",
        "articles": 2,
        "quantite": "3.000",
        "cause": "client",
        "cause_libelle": "rendu par le client",
        "motif": "Sac déchiré",
        "auteur": "chef",
        "document_etat": None,
        "remplacant_operation_id": None,
        "remplacant_numero": None,
        "remplace_operation_id": None,
        "remplace_numero": None,
    }
    assert ligne["date_saisie"] == s.r1.date_saisie.astimezone(FUSEAU).isoformat().replace(
        "+00:00", "Z"
    )
    assert corps["depuis"] == "2026-09-01" and corps["jusqua"] == "2026-09-30"
    assert corps["tri"] == "numero" and corps["sens"] == "asc"
    assert corps["groupe"] is None and corps["sous_totaux"] is None


def test_jamais_le_telephone_du_client(s):
    reponse = lire(s.chef, f"/rapports/retours?{SEPTEMBRE}")
    assert TELEPHONE not in reponse.content.decode()
    assert all("telephone" not in e for e in reponse.json()["elements"])
    feuille = feuille_de(s.chef, f"/rapports/retours.xlsx?{SEPTEMBRE}")
    textes = {str(c) for ligne in feuille.iter_rows(values_only=True) for c in ligne}
    assert TELEPHONE not in textes


# Retour remplacé (ADR 0020)


def test_un_retour_remplace_est_rendu_marque_avec_son_remplacant(s):
    elements = json_de(s.chef, f"/rapports/retours?{SEPTEMBRE}")["elements"]
    par_id = {e["operation_id"]: e for e in elements}
    assert par_id[s.r2.pk]["document_etat"] == "remplacé"
    assert par_id[s.r2.pk]["remplacant_operation_id"] == s.r2b.pk
    assert par_id[s.r2.pk]["remplacant_numero"] == f"RET-{s.r2b.pk}"
    assert par_id[s.r2.pk]["quantite"] == "5.000"  # ce que dit le document remplacé (T994)
    assert par_id[s.r2.pk]["auteur"] == "adjoint"
    # Le corrigé, vivant, dit ce qu'il remplace ; il garde la cause et la date de l'original.
    assert par_id[s.r2b.pk]["document_etat"] is None
    assert par_id[s.r2b.pk]["remplace_operation_id"] == s.r2.pk
    assert par_id[s.r2b.pk]["remplace_numero"] == f"RET-{s.r2.pk}"
    assert par_id[s.r2b.pk]["quantite"] == "4.000"
    assert par_id[s.r2b.pk]["cause"] == "erreur_saisie"
    assert par_id[s.r2b.pk]["date_reelle"] == "2026-09-10T10:00:00Z"
    assert par_id[s.r2b.pk]["motif"] == "Quatre et non cinq"


def test_la_contre_passation_d_un_retour_n_est_pas_un_retour(s):
    assert s.contre_passation.nature == Nature.CONTRE_PASSATION
    assert s.contre_passation.annule_id == s.r2.pk
    assert sorted(ids(s.chef)) == sorted(attendus(s, "r1", "r2", "r2b", "r3", "r4"))
    assert s.contre_passation.pk not in ids(s.chef)


# Périmètre (ADR 0009, 0016, T990)


def test_le_chef_lit_tous_les_retours(s):
    assert ids(s.chef) == attendus(s, "r2b", "r2", "r4", "r3", "r1")


def test_un_gestionnaire_ne_lit_que_les_retours_de_ses_sites(s):
    # Le gestionnaire de MAG1 lit aussi le retour remis à l'entrepôt de MAG1 (ADR 0016).
    gerant = compte(s.mag1)
    assert ids(gerant) == attendus(s, "r2b", "r2", "r3", "r1")
    assert ids(compte(s.mag2)) == attendus(s, "r4")


def test_qui_ne_lit_que_l_entrepot_ne_voit_pas_les_retours_des_commandes(s):
    # Il ne lit ni la commande ni son client (T892) : la liste ne les lui dit pas.
    gardien = compte(s.dep1)
    assert ids(gardien) == []
    feuille = feuille_de(gardien, f"/rapports/retours.xlsx?{SEPTEMBRE}")
    assert feuille.max_row == 1


def test_un_compte_sans_site_ne_lit_rien(s):
    assert ids(compte()) == []


def test_un_site_hors_de_la_lecture_repond_403(s):
    gerant = compte(s.mag1)
    for chemin in ("/rapports/retours", "/rapports/retours.xlsx"):
        assert lire(gerant, f"{chemin}?site={s.mag2.pk}").status_code == 403
        assert lire(gerant, f"{chemin}?site={s.dep1.pk}").status_code == 200
        assert lire(gerant, f"{chemin}?magasin={s.mag2.pk}").status_code == 403
        assert lire(gerant, f"{chemin}?site=999999").status_code == 403


# Filtres


def test_filtre_par_site(s):
    assert ids(s.chef, f"site={s.dep1.pk}") == attendus(s, "r3")
    assert ids(s.chef, f"site={s.mag2.pk}") == attendus(s, "r4")
    assert ids(s.chef, f"site={s.mag1.pk}") == attendus(s, "r2b", "r2", "r1")


def test_filtre_par_magasin_avec_ses_entrepots(s):
    assert ids(s.chef, f"magasin={s.mag1.pk}") == attendus(s, "r2b", "r2", "r3", "r1")
    assert ids(s.chef, f"magasin={s.mag2.pk}") == attendus(s, "r4")
    # Le gestionnaire du magasin a ainsi les retours de son entrepôt, sans le lire (T991).
    assert ids(compte(s.mag1), f"magasin={s.mag1.pk}") == attendus(s, "r2b", "r2", "r3", "r1")


def test_un_entrepot_n_est_pas_un_magasin(s):
    reponse = lire(s.chef, f"/rapports/retours?magasin={s.dep1.pk}")
    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"magasin": "Ce site n'est pas un magasin."}


def test_filtre_par_client(s):
    assert ids(s.chef, f"client={s.traore.pk}") == attendus(s, "r3")
    assert ids(s.chef, f"client={s.kone.pk}") == attendus(s, "r2b", "r2", "r4", "r1")
    assert ids(s.chef, "client=999999") == []


def test_filtre_par_commande_numero_ou_morceau(s):
    assert ids(s.chef, f"commande=CMD-{s.c2.pk}") == attendus(s, "r3")
    assert ids(s.chef, f"commande=cmd-{s.c3.pk}") == attendus(s, "r4")
    assert ids(s.chef, f"commande={s.c1.pk}") == attendus(s, "r2b", "r2", "r1")
    # Un morceau commun à tous les numéros : tout ; un morceau d'aucun : rien.
    assert ids(s.chef, "commande=cmd-") == attendus(s, "r2b", "r2", "r4", "r3", "r1")
    assert ids(s.chef, "commande=CMD-0") == []
    # Vide ou blanc : pas de filtre.
    assert len(ids(s.chef, "commande=%20")) == 5


def test_le_filtre_de_commande_ne_dit_rien_hors_du_perimetre(s):
    assert ids(compte(s.mag2), f"commande=CMD-{s.c1.pk}") == []


def test_filtre_par_article(s):
    assert ids(s.chef, f"article={s.sucre.pk}") == attendus(s, "r1")
    assert ids(s.chef, f"article={s.riz.pk}") == attendus(s, "r2b", "r2", "r4", "r3", "r1")
    assert ids(s.chef, f"article={s.huile.pk}") == []
    # Un retour de deux articles reste une ligne, avec ses deux articles.
    (ligne,) = json_de(
        s.chef, f"/rapports/retours?{SEPTEMBRE}&article={s.riz.pk}&site={s.mag1.pk}"
    )["elements"][2:]
    assert (ligne["operation_id"], ligne["articles"], ligne["quantite"]) == (s.r1.pk, 2, "3.000")


def test_filtre_par_cause(s):
    assert ids(s.chef, "cause=erreur_saisie") == attendus(s, "r2b", "r2")
    assert ids(s.chef, "cause=client") == attendus(s, "r4", "r3", "r1")
    assert lire(s.chef, "/rapports/retours?cause=rupture").status_code == 422


def test_filtre_par_auteur(s):
    assert ids(s.chef, f"auteur={s.adjoint.pk}") == attendus(s, "r2")
    assert ids(s.chef, f"auteur={s.chef.pk}") == attendus(s, "r2b", "r4", "r3", "r1")


def test_filtre_par_periode_sur_la_date_reelle(s):
    elements, corps = toutes_les_pages(
        s.chef, "/rapports/retours?depuis=2026-09-07&jusqua=2026-09-09", 50
    )
    assert [e["operation_id"] for e in elements] == attendus(s, "r4", "r3")
    assert corps["depuis"] == "2026-09-07" and corps["jusqua"] == "2026-09-09"
    elements, _ = toutes_les_pages(s.chef, "/rapports/retours?depuis=2026-09-10", 50)
    assert [e["operation_id"] for e in elements] == attendus(s, "r2b", "r2")


def test_periode_inversee_ou_mal_formee(s):
    assert lire(s.chef, "/rapports/retours?depuis=2026-09-09&jusqua=2026-09-07").status_code == 422
    assert lire(s.chef, "/rapports/retours?depuis=2026-09-09T10:00").status_code == 422


def test_filtres_combines(s):
    filtres = f"client={s.kone.pk}&cause=client&magasin={s.mag1.pk}"
    assert ids(s.chef, filtres) == attendus(s, "r1")


def test_sans_periode_les_90_derniers_jours():
    """Dates relatives au jour du test (T667) : un retour d'il y a 100 jours n'y est pas, un
    retour d'hier y est."""
    chef = Utilisateur.objects.create_superuser(username="chef")
    mag = Site.objects.create(code="MAG1", nom="Magasin 1", nature=Site.Nature.MAGASIN)
    riz = Article.objects.create(code="RIZ", nom="Riz 50 kg")
    client = Client.objects.create(nom="Boutique Koné", quartier="Médina Coura")
    maintenant = timezone.now()
    stock_initial(chef, mag, maintenant - timedelta(days=200), (riz, "50"))
    vieux = maintenant - timedelta(days=100)
    cmd = commande(chef, client, mag, vieux, (riz, "10", mag))
    livree = livraison(chef, cmd, mag, vieux + timedelta(hours=1), (riz, "10"))
    retour(chef, livree, mag, vieux + timedelta(hours=2), (riz, "1"))
    hier = maintenant - timedelta(days=1)
    recent = retour(chef, livree, mag, hier, (riz, "2")).operation
    corps = json_de(chef, "/rapports/retours")
    assert [e["operation_id"] for e in corps["elements"]] == [recent.pk]
    assert (
        corps["depuis"] == (maintenant.astimezone(FUSEAU).date() - timedelta(days=90)).isoformat()
    )
    assert corps["jusqua"] is None
    feuille = feuille_de(chef, "/rapports/retours.xlsx")
    assert [r[1] for r in feuille.iter_rows(min_row=2, values_only=True)] == [f"RET-{recent.pk}"]


# Tri (A-20) : toute colonne du fichier, dans les deux sens


TRIS_CROISSANTS = {
    "date_reelle": ("r1", "r3", "r4", "r2", "r2b"),
    "numero": ("r2", "r1", "r3", "r4", "r2b"),
    "client_nom": ("r3", "r1", "r4", "r2", "r2b"),
    "client_quartier": ("r3", "r1", "r4", "r2", "r2b"),
    "commande_numero": ("r1", "r2", "r2b", "r3", "r4"),
    "livraison_numero": ("r1", "r2", "r2b", "r3", "r4"),
    "site_code": ("r3", "r1", "r2", "r2b", "r4"),
    "site_nom": ("r3", "r1", "r2", "r2b", "r4"),
    "articles": ("r3", "r4", "r2", "r2b", "r1"),
    "quantite": ("r4", "r1", "r3", "r2b", "r2"),
    "cause_libelle": ("r1", "r3", "r4", "r2", "r2b"),
    "motif": ("r2", "r2b", "r1", "r4", "r3"),
    "auteur": ("r2", "r1", "r3", "r4", "r2b"),
    "date_saisie": ("r2", "r1", "r3", "r4", "r2b"),  # l'ordre d'écriture du scénario
    "document_etat": ("r2", "r1", "r3", "r4", "r2b"),
    "remplacant_numero": ("r2", "r1", "r3", "r4", "r2b"),
    "remplace_numero": ("r2b", "r1", "r3", "r4", "r2"),
}

TRIS_DECROISSANTS = {
    "date_reelle": ("r2b", "r2", "r4", "r3", "r1"),
    "client_nom": ("r2b", "r2", "r4", "r1", "r3"),
    "numero": ("r2b", "r4", "r3", "r1", "r2"),
    "quantite": ("r2", "r2b", "r3", "r1", "r4"),
    "articles": ("r1", "r2b", "r2", "r4", "r3"),
    # Les vides viennent en dernier dans les deux sens (T701).
    "document_etat": ("r2", "r2b", "r4", "r3", "r1"),
    "remplace_numero": ("r2b", "r2", "r4", "r3", "r1"),
}


def test_chaque_colonne_du_fichier_se_trie():
    assert set(TRIS_CROISSANTS) == set(ORDRE_RETOURS.colonnes)
    assert set(ORDRE_RETOURS.colonnes) == {c.cle for c in COLONNES_RETOURS}


@pytest.mark.parametrize("colonne", sorted(TRIS_CROISSANTS))
def test_tri_croissant(s, colonne):
    assert ids(s.chef, f"tri={colonne}&sens=asc") == attendus(s, *TRIS_CROISSANTS[colonne])
    if colonne != "date_reelle":  # une autre colonne sans `sens` est croissante (T701)
        assert ids(s.chef, f"tri={colonne}") == attendus(s, *TRIS_CROISSANTS[colonne])


@pytest.mark.parametrize("colonne", sorted(TRIS_DECROISSANTS))
def test_tri_decroissant(s, colonne):
    assert ids(s.chef, f"tri={colonne}&sens=desc") == attendus(s, *TRIS_DECROISSANTS[colonne])


def test_tri_par_defaut_et_sens_seul(s):
    corps = json_de(s.chef, f"/rapports/retours?{SEPTEMBRE}")
    assert (corps["tri"], corps["sens"]) == ("date_reelle", "desc")
    assert ids(s.chef) == attendus(s, *TRIS_DECROISSANTS["date_reelle"])
    assert ids(s.chef, "tri=date_reelle") == attendus(s, *TRIS_DECROISSANTS["date_reelle"])
    # `sens` seul renverse la colonne par défaut (T701).
    assert ids(s.chef, "sens=asc") == attendus(s, *TRIS_CROISSANTS["date_reelle"])


def test_tri_inconnu_422(s):
    for valeur in ("tri=telephone", "tri=client_id", "tri=cause", "sens=haut"):
        assert lire(s.chef, f"/rapports/retours?{valeur}").status_code == 422
        assert lire(s.chef, f"/rapports/retours.xlsx?{valeur}").status_code == 422


# Pages


def test_pagination(s):
    pages = [
        json_de(s.chef, f"/rapports/retours?{SEPTEMBRE}&par_page=2&page={n}") for n in (1, 2, 3)
    ]
    assert [p["total"] for p in pages] == [5, 5, 5]
    assert [[e["operation_id"] for e in p["elements"]] for p in pages] == [
        attendus(s, "r2b", "r2"),
        attendus(s, "r4", "r3"),
        attendus(s, "r1"),
    ]
    assert json_de(s.chef, f"/rapports/retours?{SEPTEMBRE}&par_page=2&page=4")["elements"] == []
    assert lire(s.chef, "/rapports/retours?par_page=201").status_code == 422


# Excel et écran : mêmes lignes, même ordre


EN_TETES = [
    "Date réelle",
    "Numéro",
    "Client",
    "Quartier",
    "Commande",
    "Livraison",
    "Site",
    "Nom du site",
    "Articles",
    "Quantité rendue",
    "Cause",
    "Motif",
    "Auteur",
    "Date de saisie",
    "État du document",
    "Remplacé par",
    "Remplace",
]


@pytest.mark.parametrize(
    "filtres",
    ["", "tri=client_nom", "tri=quantite&sens=desc", "cause=client", "magasin={mag1}"],
)
def test_excel_et_ecran_memes_lignes_meme_ordre(s, filtres):
    filtres = filtres.format(mag1=s.mag1.pk)
    elements, _ = toutes_les_pages(s.chef, f"/rapports/retours?{SEPTEMBRE}&{filtres}", 2)
    feuille = feuille_de(s.chef, f"/rapports/retours.xlsx?{SEPTEMBRE}&{filtres}")
    lignes = list(feuille.iter_rows(values_only=True))
    assert list(lignes[0]) == EN_TETES
    assert [r[1] for r in lignes[1:]] == [e["numero"] for e in elements]
    assert [r[2] for r in lignes[1:]] == [e["client_nom"] for e in elements]
    assert [r[9] for r in lignes[1:]] == [D(e["quantite"]) for e in elements]


def test_excel_une_ligne_et_le_remplace(s):
    feuille = feuille_de(s.chef, f"/rapports/retours.xlsx?{SEPTEMBRE}&tri=numero")
    lignes = list(feuille.iter_rows(min_row=2, values_only=True))
    r2, r1 = lignes[0], lignes[1]
    assert r1[1:] == (
        f"RET-{s.r1.pk}",
        "Boutique Koné",
        "Médina Coura",
        f"CMD-{s.c1.pk}",
        f"LIV-{s.l1.pk}",
        "MAG1",
        "Magasin 1",
        2,
        D("3.000"),
        "rendu par le client",
        "Sac déchiré",
        "chef",
        r1[13],  # date de saisie, à l'heure de l'écriture
        None,
        None,
        None,
    )
    assert r1[0].isoformat() == "2026-09-04T10:00:00"  # heure de Bamako, sans fuseau
    assert (r2[1], r2[14], r2[15], r2[16]) == (
        f"RET-{s.r2.pk}",
        "remplacé",
        f"RET-{s.r2b.pk}",
        None,
    )
    assert feuille.cell(row=2, column=10).number_format == "0.000"


def test_nom_du_fichier(s):
    reponse = lire(s.chef, f"/rapports/retours.xlsx?{SEPTEMBRE}")
    assert reponse["Content-Disposition"] == (
        'attachment; filename="retours_2026-09-01_au_2026-09-30.xlsx"'
    )
