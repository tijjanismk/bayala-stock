"""A-23 : routes des déplacements (ADR 0024) ; envoi et réception directs retirés.

Critères de la ligne A-23 : balayage des portes (`test_api_balayage.py`, exemples dans
`tests/exemples_transferts.py`) ; validation sans le droit : 403 ; refus de stock dit par
ligne ; routes retirées : 404 ; liste des brouillons à valider, périmètre respecté. Puis :
création, lecture, modification, rejet, clés (ADR 0007), saisie stricte.
"""

import json
import uuid
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from plancher import creuser
from unites import unite

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Site
from stock.deplacements import DEPLACEMENT_INCONNU
from stock.entrees import saisir_entree
from stock.models import Deplacement, Nature, Operation, Solde
from stock.transferts import envoyer_transfert

pytestmark = pytest.mark.django_db

PREPARER = "stock.envoyer_transfert"
VALIDER = "stock.valider_deplacement"


def compte(*sites, droits=()):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return Utilisateur.objects.get(pk=u.pk)


def connecte(utilisateur):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur


def envoyer(navigateur, methode, chemin, donnees, cle="nouvelle"):
    entetes = {}
    if cle == "nouvelle":
        entetes["Idempotency-Key"] = str(uuid.uuid4())
    elif cle is not None:
        entetes["Idempotency-Key"] = cle
    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json", headers=entetes
    )


def lire(navigateur, chemin):
    return navigateur.get(f"/api{chemin}")


@pytest.fixture
def a():
    return Site.objects.create(code="MAGA", nom="Magasin A", nature="magasin")


@pytest.fixture
def b(a):
    return Site.objects.create(code="MAGB", nom="Entrepôt B", nature="depot", magasin=a)


@pytest.fixture
def c():
    return Site.objects.create(code="MAGC", nom="Magasin C", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg", unite_id=unite("sac"))


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


@pytest.fixture
def admin():
    return Utilisateur.objects.create_superuser(username="admin")


@pytest.fixture
def stock_a(admin, a, riz):
    saisir_entree(
        admin, site=a, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "50")]
    )


@pytest.fixture
def gestionnaire_a(a):
    return connecte(compte(a, droits=[PREPARER]))


@pytest.fixture
def chef(a):
    return connecte(compte(a, droits=[PREPARER, VALIDER]))


def corps(origine, destination, *lignes):
    return {
        "origine": origine.pk,
        "destination": destination.pk,
        "lignes": [{"article": article.pk, "quantite": q} for article, q in lignes],
    }


def preparer(navigateur, origine, destination, *lignes):
    reponse = envoyer(navigateur, "post", "/deplacements", corps(origine, destination, *lignes))
    assert reponse.status_code == 201, reponse.json()
    return reponse.json()


def solde(site, article):
    valeur = Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True)
    return valeur.first() or D("0")


@pytest.fixture
def brouillon(stock_a, gestionnaire_a, a, b, riz):
    return preparer(gestionnaire_a, a, b, (riz, "10"))


# Critères d'A-23


def test_la_validation_sans_le_droit_rend_403(brouillon, gestionnaire_a):
    reponse = envoyer(gestionnaire_a, "post", f"/deplacements/{brouillon['id']}/validation", {})

    assert reponse.status_code == 403
    assert reponse.json()["droit"] == VALIDER
    assert Deplacement.objects.get(pk=brouillon["id"]).etat == "brouillon"


def test_la_validation_avec_le_droit_deplace_le_stock(brouillon, chef, a, b, riz):
    reponse = envoyer(chef, "post", f"/deplacements/{brouillon['id']}/validation", {})

    assert reponse.status_code == 201, reponse.json()
    corps_ = reponse.json()
    assert corps_["etat"] == "valide"
    assert corps_["envoi_numero"] == f"ENV-{corps_['envoi_id']}"
    assert corps_["reception_numero"] == f"REC-{corps_['reception_id']}"
    assert (solde(a, riz), solde(b, riz)) == (D("40"), D("10"))
    # Le journal des mouvements garde l'envoi et la réception écrits.
    natures = Operation.objects.filter(pk__in=[corps_["envoi_id"], corps_["reception_id"]])
    assert sorted(natures.values_list("nature", flat=True)) == [Nature.ENVOI, Nature.RECEPTION]


def test_un_manque_de_stock_ne_refuse_plus_la_validation(
    stock_a, gestionnaire_a, chef, a, b, riz, mil
):
    """Avant M-25 : 422, les deux lignes refusées, le brouillon laissé (ADR 0027)."""
    brouillon = preparer(gestionnaire_a, a, b, (mil, "2"), (riz, "60"))

    reponse = envoyer(chef, "post", f"/deplacements/{brouillon['id']}/validation", {})

    assert reponse.status_code == 201, reponse.json()
    assert lire(chef, f"/deplacements/{brouillon['id']}").json()["etat"] == "valide"
    assert (solde(a, mil), solde(a, riz)) == (-2, -10)
    assert (solde(b, mil), solde(b, riz)) == (2, 60)


def test_un_refus_de_ligne_est_dit_par_ligne(admin, stock_a, gestionnaire_a, chef, a, b, riz, mil):
    creuser(admin, a, riz)
    brouillon = preparer(gestionnaire_a, a, b, (mil, "2"), (riz, "60"))

    reponse = envoyer(chef, "post", f"/deplacements/{brouillon['id']}/validation", {})

    assert reponse.status_code == 422
    lignes = reponse.json()["lignes"]
    assert [(ligne["rang"], ligne["code"]) for ligne in lignes] == [(2, "RIZ")]
    assert all(ligne["site_id"] == a.pk for ligne in lignes)
    assert lire(chef, f"/deplacements/{brouillon['id']}").json()["etat"] == "brouillon"


@pytest.mark.parametrize(
    "chemin",
    [
        "/transferts/{envoi}/reception",  # réception et retour à l'expéditeur
        "/rapports/transit",
        "/rapports/transit.xlsx",
        "/rapports/ecarts",
        "/rapports/ecarts.xlsx",
    ],
)
def test_les_routes_retirees_repondent_404(admin, stock_a, a, b, riz, chemin):
    envoi = envoyer_transfert(
        admin,
        site=a,
        site_destination=b,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "1")],
    )
    chemin = chemin.format(envoi=envoi.operation.pk)
    navigateur = connecte(admin)
    donnees = {"site": b.pk, "retour_expediteur": False, "lignes": []}

    assert lire(navigateur, chemin).status_code == 404
    assert envoyer(navigateur, "post", chemin, donnees).status_code == 404


def test_l_envoi_direct_est_retire_la_liste_des_transferts_reste(admin, stock_a, a, b, riz):
    """`/transferts` garde sa lecture (liste, A-4) : un POST y répond 405, pas 404 (T828)."""
    navigateur = connecte(admin)
    donnees = {"site": a.pk, "site_destination": b.pk, "lignes": []}

    reponse = envoyer(navigateur, "post", "/transferts", donnees)

    assert reponse.status_code == 405
    assert lire(navigateur, "/transferts").status_code == 200
    assert not Operation.objects.filter(nature=Nature.ENVOI).exists()


def test_la_liste_des_brouillons_a_valider_respecte_le_perimetre(stock_a, admin, a, b, c, riz):
    saisir_entree(
        admin, site=c, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "5")]
    )
    de_a = preparer(connecte(compte(a, droits=[PREPARER])), a, b, (riz, "1"))
    entrepot_c = Site.objects.create(code="DC", nom="Entrepôt C", nature="depot", magasin=c)
    de_c = preparer(connecte(compte(c, droits=[PREPARER])), c, entrepot_c, (riz, "1"))
    valide = preparer(connecte(admin), a, c, (riz, "2"))
    envoyer(connecte(admin), "post", f"/deplacements/{valide['id']}/validation", {})

    def ids(navigateur, filtre=""):
        reponse = lire(navigateur, f"/deplacements{filtre}")
        assert reponse.status_code == 200, reponse.json()
        return sorted(element["id"] for element in reponse.json()["elements"])

    valideur_de_a = connecte(compte(a, droits=[VALIDER]))
    assert ids(valideur_de_a, "?etat=brouillon") == [de_a["id"]]
    assert ids(valideur_de_a, "?etat=valide") == [valide["id"]]
    assert ids(valideur_de_a) == sorted([de_a["id"], valide["id"]])  # tous, par défaut
    destination_b = connecte(compte(b))
    assert ids(destination_b, "?etat=brouillon") == [de_a["id"]]
    assert ids(connecte(admin), "?etat=brouillon") == sorted([de_a["id"], de_c["id"]])
    assert lire(
        connecte(compte(Site.objects.create(code="X", nom="X", nature="magasin"))), "/deplacements"
    ).json() == {"elements": [], "total": 0}
    assert lire(valideur_de_a, "/deplacements?etat=en_transit").status_code == 422


# Création, lecture, modification, rejet


def test_creer_rend_le_brouillon_et_n_ecrit_aucun_stock(stock_a, gestionnaire_a, a, b, riz):
    detail = preparer(gestionnaire_a, a, b, (riz, "12.5"))

    assert detail["numero"] == f"DPL-{detail['id']}"
    assert (detail["etat"], detail["origine_code"], detail["destination_code"]) == (
        "brouillon",
        "MAGA",
        "MAGB",
    )
    assert detail["lignes"] == [
        {
            "article_id": riz.pk,
            "code": "RIZ",
            "nom": "Riz 50 kg",
            "unite": "sac",
            "quantite": "12.500",
        }
    ]
    assert (detail["envoi_id"], detail["validateur"], detail["articles"]) == (None, None, 1)
    assert (solde(a, riz), solde(b, riz)) == (D("50"), D("0"))


def test_creer_sans_cle_400_et_rejeu_rend_le_meme_corps(stock_a, gestionnaire_a, a, b, riz):
    donnees = corps(a, b, (riz, "1"))
    assert envoyer(gestionnaire_a, "post", "/deplacements", donnees, cle=None).status_code == 400
    cle = str(uuid.uuid4())
    premier = envoyer(gestionnaire_a, "post", "/deplacements", donnees, cle=cle)
    second = envoyer(gestionnaire_a, "post", "/deplacements", donnees, cle=cle)

    assert premier.status_code == second.status_code == 201
    assert premier.json() == second.json()
    assert Deplacement.objects.count() == 1


def test_creer_hors_de_son_site_rend_403(gestionnaire_a, b, c, riz):
    reponse = envoyer(gestionnaire_a, "post", "/deplacements", corps(c, b, (riz, "1")))
    assert reponse.status_code == 403


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [("origine", "1"), ("destination", True), ("lignes", "riz"), ("inconnu", 1)],
)
def test_une_saisie_lache_est_refusee(stock_a, gestionnaire_a, a, b, riz, champ, valeur):
    donnees = {**corps(a, b, (riz, "1")), champ: valeur}
    reponse = envoyer(gestionnaire_a, "post", "/deplacements", donnees)
    assert reponse.status_code == 422


def test_une_quantite_en_nombre_json_est_refusee(gestionnaire_a, a, b, riz):
    donnees = {"origine": a.pk, "destination": b.pk, "lignes": [{"article": riz.pk, "quantite": 1}]}
    assert envoyer(gestionnaire_a, "post", "/deplacements", donnees).status_code == 422


def test_un_deplacement_d_ailleurs_se_lit_comme_un_inconnu(brouillon, c):
    de_c = connecte(compte(c, droits=[PREPARER, VALIDER]))
    for chemin in (f"/deplacements/{brouillon['id']}", "/deplacements/999999"):
        reponse = lire(de_c, chemin)
        assert (reponse.status_code, reponse.json()) == (404, {"detail": DEPLACEMENT_INCONNU})
    for methode, suffixe, donnees in [
        ("patch", "", {"destination": c.pk, "lignes": []}),
        ("post", "/rejet", {"motif": "doublon"}),
        ("post", "/validation", {}),
    ]:
        reponse = envoyer(de_c, methode, f"/deplacements/{brouillon['id']}{suffixe}", donnees)
        assert (reponse.status_code, reponse.json()) == (404, {"detail": DEPLACEMENT_INCONNU})


def test_la_destination_lit_le_brouillon(brouillon, b):
    reponse = lire(connecte(compte(b)), f"/deplacements/{brouillon['id']}")
    assert (reponse.status_code, reponse.json()["id"]) == (200, brouillon["id"])


def test_modifier_un_brouillon(brouillon, gestionnaire_a, a, riz, mil):
    destination = Site.objects.create(code="DC", nom="Entrepôt C", nature="depot", magasin=a)
    reponse = envoyer(
        gestionnaire_a,
        "patch",
        f"/deplacements/{brouillon['id']}",
        {
            "destination": destination.pk,
            "lignes": [{"article": riz.pk, "quantite": "4"}, {"article": mil.pk, "quantite": "1"}],
        },
        cle=None,
    )

    assert reponse.status_code == 200, reponse.json()
    detail = reponse.json()
    assert detail["destination_id"] == destination.pk
    assert [(ligne["code"], ligne["quantite"]) for ligne in detail["lignes"]] == [
        ("RIZ", "4.000"),
        ("MIL", "1.000"),
    ]


def test_rejeter_sans_motif_422_puis_avec_motif(brouillon, chef):
    chemin = f"/deplacements/{brouillon['id']}/rejet"
    sans = envoyer(chef, "post", chemin, {"motif": "  "}, cle=None)
    assert (sans.status_code, sans.json()["champs"]) == (422, {"motif": "Un rejet porte un motif."})

    avec = envoyer(chef, "post", chemin, {"motif": "doublon"}, cle=None)
    assert avec.status_code == 200, avec.json()
    assert (avec.json()["etat"], avec.json()["motif_rejet"]) == ("rejete", "doublon")
    encore = envoyer(
        chef,
        "patch",
        f"/deplacements/{brouillon['id']}",
        {
            "destination": brouillon["destination_id"],
            "lignes": [{"article": brouillon["lignes"][0]["article_id"], "quantite": "1"}],
        },
        cle=None,
    )
    assert encore.status_code == 422
    assert "ne change plus" in encore.json()["detail"]


def test_rejeter_sans_le_droit_rend_403(brouillon, gestionnaire_a):
    reponse = envoyer(
        gestionnaire_a, "post", f"/deplacements/{brouillon['id']}/rejet", {"motif": "x"}
    )
    assert (reponse.status_code, reponse.json()["droit"]) == (403, VALIDER)


# Validation : clé, date, propre brouillon


def test_valider_sans_cle_400_et_rejeu_rend_le_meme_corps(brouillon, chef, a, riz):
    chemin = f"/deplacements/{brouillon['id']}/validation"
    assert envoyer(chef, "post", chemin, {}, cle=None).status_code == 400
    cle = str(uuid.uuid4())
    premier = envoyer(chef, "post", chemin, {}, cle=cle)
    second = envoyer(chef, "post", chemin, {}, cle=cle)

    assert premier.status_code == second.status_code == 201
    assert premier.json() == second.json()
    assert solde(a, riz) == D("40")


def test_la_cle_d_une_validation_rejouee_sur_un_autre_deplacement_rend_409(
    stock_a, gestionnaire_a, chef, a, b, riz
):
    premier = preparer(gestionnaire_a, a, b, (riz, "1"))
    second = preparer(gestionnaire_a, a, b, (riz, "1"))
    cle = str(uuid.uuid4())
    envoyer(chef, "post", f"/deplacements/{premier['id']}/validation", {}, cle=cle)

    reponse = envoyer(chef, "post", f"/deplacements/{second['id']}/validation", {}, cle=cle)

    assert reponse.status_code == 409
    assert Deplacement.objects.get(pk=second["id"]).etat == "brouillon"


def test_sans_date_la_validation_prend_l_heure_du_serveur(brouillon, chef):
    avant = timezone.now()
    detail = envoyer(chef, "post", f"/deplacements/{brouillon['id']}/validation", {}).json()
    envoi = Operation.objects.get(pk=detail["envoi_id"])
    reception = Operation.objects.get(pk=detail["reception_id"])
    assert envoi.date_reelle == reception.date_reelle >= avant
    assert detail["date_reelle"] is not None


def test_le_chef_valide_son_propre_brouillon(stock_a, chef, a, b, riz):
    brouillon = preparer(chef, a, b, (riz, "3"))
    reponse = envoyer(chef, "post", f"/deplacements/{brouillon['id']}/validation", {})
    assert reponse.status_code == 201
    assert reponse.json()["auteur"] == reponse.json()["validateur"]
