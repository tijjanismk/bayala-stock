"""A-3 : routes des commandes, des livraisons et des annulations (T104, T183, T191 à T197).

Par le vrai client de Django (en-têtes, cookies, CSRF), comme un navigateur.
"""

import json
import uuid
from datetime import datetime

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from unites import unite

from audit.models import JournalAudit
from commandes.models import Annulation, Commande, Livraison
from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Solde

pytestmark = pytest.mark.django_db

SAISIR = "commandes.saisir_commande"
LIVRER = "commandes.livrer"
ANNULER = "commandes.annuler_non_livre"


# Données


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


def connecte(*sites, droits=(SAISIR, LIVRER, ANNULER)):
    navigateur = Navigateur()
    navigateur.force_login(compte(*sites, droits=droits))
    return navigateur


def envoyer(navigateur, methode, chemin, donnees, cle=None):
    entetes = {} if cle is None else {"Idempotency-Key": str(cle)}
    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json", headers=entetes
    )


@pytest.fixture
def m1():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature="magasin")


@pytest.fixture
def m2():
    return Site.objects.create(code="M2", nom="Magasin de Kalaban", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


@pytest.fixture
def awa():
    return Client.objects.create(nom="Awa Traoré")


def stock(site, article, quantite):
    saisir_entree(
        Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}"),
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def commander(navigateur, client, magasin, *lignes, cle=None):
    corps = {
        "client": client.pk,
        "magasin": magasin.pk,
        "lignes": [{"article": a.pk, "quantite": q} for a, q in lignes],
    }
    reponse = envoyer(navigateur, "post", "/commandes", corps, cle or uuid.uuid4())
    assert reponse.status_code == 201, reponse.json()
    return reponse.json()


def livrer(navigateur, commande_id, site, *lignes, cle=None):
    corps = {"site": site.pk, "lignes": [{"article": a.pk, "quantite": q} for a, q in lignes]}
    return envoyer(
        navigateur, "post", f"/commandes/{commande_id}/livraisons", corps, cle or uuid.uuid4()
    )


def annuler_tout(navigateur, commande_id, cle=None):
    corps = {"cause": "client", "motif": "Le client renonce", "toute_la_commande": True}
    return envoyer(
        navigateur, "post", f"/commandes/{commande_id}/annulations", corps, cle or uuid.uuid4()
    )


def par_article(detail):
    return {ligne["article_id"]: ligne for ligne in detail["lignes"]}


# Critère : parcours complet


def test_parcours_commande_livraison_partielle_annulation_du_reste_commande_soldee(
    m1, riz, mil, awa
):
    stock(m1, riz, "5")
    vendeur = connecte(m1)

    commande = commander(vendeur, awa, m1, (riz, "10"), (mil, "4"))
    assert {a: ligne["reste"] for a, ligne in par_article(commande).items()} == {
        riz.pk: "10.000",
        mil.pk: "4.000",
    }
    assert commande["soldee_le"] is None and commande["figee_le"] is None

    livraison = livrer(vendeur, commande["id"], m1, (riz, "5"))
    assert livraison.status_code == 201, livraison.json()
    assert livraison.json()["lignes"] == [
        {"article_id": riz.pk, "site_id": m1.pk, "site_code": m1.code, "quantite": "5.000"}
    ]

    detail = vendeur.get(f"/api/commandes/{commande['id']}").json()
    lignes = par_article(detail)
    assert (lignes[riz.pk]["livre"], lignes[riz.pk]["reste"]) == ("5.000", "5.000")
    assert lignes[mil.pk]["reste"] == "4.000"
    assert detail["figee_le"] is not None and detail["soldee_le"] is None

    annulation = annuler_tout(vendeur, commande["id"])
    assert annulation.status_code == 201, annulation.json()
    assert {(x["article_id"], x["quantite"]) for x in annulation.json()["lignes"]} == {
        (riz.pk, "5.000"),
        (mil.pk, "4.000"),
    }

    detail = vendeur.get(f"/api/commandes/{commande['id']}").json()
    assert detail["soldee_le"] is not None
    assert {ligne["reste"] for ligne in detail["lignes"]} == {"0.000"}
    assert par_article(detail)[riz.pk]["annule"] == "5.000"
    ouvertes = vendeur.get("/api/commandes", {"etat": "ouvertes"}).json()
    assert (ouvertes["elements"], ouvertes["total"]) == ([], 0)  # A-31 : la page dit aussi son tri


# Critère : modification après livraison, 409


def test_une_modification_apres_livraison_repond_409_avec_un_message(m1, riz, mil, awa):
    stock(m1, riz, "5")
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"), (mil, "2"))
    assert livrer(vendeur, commande["id"], m1, (riz, "1")).status_code == 201
    autre = Article.objects.create(code="SUC", nom="Sucre")

    reponses = [
        envoyer(
            vendeur, "patch", f"/commandes/{commande['id']}/lignes/{riz.pk}", {"quantite": "9"}
        ),
        envoyer(
            vendeur,
            "post",
            f"/commandes/{commande['id']}/lignes",
            {"article": autre.pk, "quantite": "1"},
        ),
        envoyer(vendeur, "post", f"/commandes/{commande['id']}/lignes/{mil.pk}/retrait", {}),
    ]

    for reponse in reponses:
        assert reponse.status_code == 409
        assert "figée" in reponse.json()["detail"]
    lignes = par_article(vendeur.get(f"/api/commandes/{commande['id']}").json())
    assert set(lignes) == {riz.pk, mil.pk} and lignes[riz.pk]["quantite"] == "3.000"


def test_une_commande_non_figee_se_modifie(m1, riz, mil, awa):
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"))
    chemin = f"/commandes/{commande['id']}/lignes"

    ajout = envoyer(vendeur, "post", chemin, {"article": mil.pk, "quantite": "2"})
    change = envoyer(vendeur, "patch", f"{chemin}/{riz.pk}", {"quantite": "7.5"})
    retrait = envoyer(vendeur, "post", f"{chemin}/{mil.pk}/retrait", {})
    dernier = envoyer(vendeur, "post", f"{chemin}/{riz.pk}/retrait", {})

    assert ajout.status_code == 201 and set(par_article(ajout.json())) == {riz.pk, mil.pk}
    assert par_article(change.json())[riz.pk]["quantite"] == "7.500"
    assert retrait.status_code == 200 and set(par_article(retrait.json())) == {riz.pk}
    assert dernier.status_code == 422  # jamais la dernière ligne (H51)


# Critère : liste des commandes ouvertes d'un magasin


def test_la_liste_des_commandes_ouvertes_d_un_magasin_est_exacte(m1, m2, riz, awa):
    chef = connecte(m1, m2)
    ouverte = commander(chef, awa, m1, (riz, "1"))
    soldee = commander(chef, awa, m1, (riz, "1"))
    assert annuler_tout(chef, soldee["id"]).status_code == 201
    commander(chef, awa, m2, (riz, "1"))
    bintou = Client.objects.create(nom="Bintou Diarra")
    autre_client = commander(chef, bintou, m1, (riz, "2"))

    ouvertes = chef.get("/api/commandes", {"magasin": m1.pk, "etat": "ouvertes"}).json()
    soldees = chef.get("/api/commandes", {"magasin": m1.pk, "etat": "soldees"}).json()
    d_awa = chef.get("/api/commandes", {"magasin": m1.pk, "client": awa.pk}).json()

    assert ouvertes["total"] == 2
    assert {c["id"] for c in ouvertes["elements"]} == {ouverte["id"], autre_client["id"]}
    assert [c["id"] for c in soldees["elements"]] == [soldee["id"]]
    assert {c["id"] for c in d_awa["elements"]} == {ouverte["id"], soldee["id"]}
    # A-31 : les ouvertes viennent de la plus ancienne à la plus récente ; on lit par l'id.
    (element,) = [c for c in ouvertes["elements"] if c["id"] == autre_client["id"]]
    assert (element["magasin_code"], element["client_nom"]) == ("M1", "Bintou Diarra")


def test_la_liste_ne_montre_que_les_magasins_lus(m1, m2, riz, awa):
    commander(connecte(m2), awa, m2, (riz, "1"))
    vendeur = connecte(m1)
    a_soi = commander(vendeur, awa, m1, (riz, "1"))

    tout = vendeur.get("/api/commandes").json()
    ailleurs = vendeur.get("/api/commandes", {"magasin": m2.pk}).json()

    assert [c["id"] for c in tout["elements"]] == [a_soi["id"]]
    assert (ailleurs["elements"], ailleurs["total"]) == ([], 0)  # T197


# Critère : même règle de clé pour créer, livrer, annuler (B6, ADR 0007)


@pytest.fixture
def gestes(m1, riz, awa):
    """Pour chaque route à clé : (chemin, corps) prêts à envoyer, et le modèle compté."""
    stock(m1, riz, "10")
    commande = commander(connecte(m1), awa, m1, (riz, "4"))
    return [
        (
            "/commandes",
            {"client": awa.pk, "magasin": m1.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]},
            Commande,
        ),
        (
            f"/commandes/{commande['id']}/livraisons",
            {"site": m1.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]},
            Livraison,
        ),
        (
            f"/commandes/{commande['id']}/annulations",
            {
                "cause": "rupture",
                "motif": "Rupture",
                "lignes": [{"article": riz.pk, "quantite": "1"}],
            },
            Annulation,
        ),
    ]


@pytest.mark.parametrize("rang", [0, 1, 2], ids=["creer", "livrer", "annuler"])
def test_sans_cle_ou_avec_une_cle_qui_n_est_pas_un_uuid_la_route_repond_400(m1, gestes, rang):
    chemin, corps, modele = gestes[rang]
    vendeur = connecte(m1)
    avant = modele.objects.count()

    sans = envoyer(vendeur, "post", chemin, corps)
    mal_formee = envoyer(vendeur, "post", chemin, corps, cle="pas-un-uuid")

    assert (sans.status_code, mal_formee.status_code) == (400, 400)
    assert sans.json()["detail"] and mal_formee.json()["detail"]
    assert modele.objects.count() == avant


@pytest.mark.parametrize("rang", [0, 1, 2], ids=["creer", "livrer", "annuler"])
def test_la_meme_cle_rejouee_rend_le_meme_corps_sans_rien_ecrire(m1, gestes, rang):
    chemin, corps, modele = gestes[rang]
    vendeur = connecte(m1)
    cle = uuid.uuid4()

    premier = envoyer(vendeur, "post", chemin, corps, cle)
    avant = modele.objects.count()
    second = envoyer(vendeur, "post", chemin, corps, cle)

    assert (premier.status_code, second.status_code) == (201, 201)
    assert second.json() == premier.json()
    assert modele.objects.count() == avant


@pytest.mark.parametrize("rang", [0, 1, 2], ids=["creer", "livrer", "annuler"])
def test_la_cle_d_un_autre_auteur_repond_409(m1, gestes, rang):
    chemin, corps, modele = gestes[rang]
    cle = uuid.uuid4()
    assert envoyer(connecte(m1), "post", chemin, corps, cle).status_code == 201
    avant = modele.objects.count()

    autre = envoyer(connecte(m1), "post", chemin, corps, cle)

    assert autre.status_code == 409 and autre.json()["detail"]
    assert modele.objects.count() == avant


# Critère : sans date réelle, l'heure du serveur


def test_sans_date_reelle_chaque_ecriture_prend_l_heure_du_serveur(m1, riz, awa):
    stock(m1, riz, "5")
    vendeur = connecte(m1)
    avant = timezone.now()

    commande = commander(vendeur, awa, m1, (riz, "3"))
    livraison = livrer(vendeur, commande["id"], m1, (riz, "1")).json()
    annulation = annuler_tout(vendeur, commande["id"]).json()
    apres = timezone.now()

    for date in (commande["date_reelle"], livraison["date_reelle"], annulation["date_reelle"]):
        assert avant <= datetime.fromisoformat(date) <= apres


def test_une_date_reelle_sans_fuseau_est_refusee_en_422(m1, riz, awa):
    corps = {
        "client": awa.pk,
        "magasin": m1.pk,
        "date_reelle": "2026-11-26T10:00:00",
        "lignes": [{"article": riz.pk, "quantite": "1"}],
    }
    reponse = envoyer(connecte(m1), "post", "/commandes", corps, uuid.uuid4())
    assert reponse.status_code == 422 and "fuseau" in reponse.json()["detail"]


def test_une_quantite_en_nombre_flottant_est_refusee(m1, riz, awa):
    corps = {"client": awa.pk, "magasin": m1.pk, "lignes": [{"article": riz.pk, "quantite": 1.5}]}
    reponse = envoyer(connecte(m1), "post", "/commandes", corps, uuid.uuid4())
    assert reponse.status_code == 422 and reponse.json()["champs"] == {
        "quantite": "Ce champ est un texte."
    }


# Critère (M-25, ADR 0027) : une livraison au-delà du stock passe ; plus aucun refus ne
# propose l'annulation du non-livré, même à qui a le droit d'annuler (T1044)


def test_un_manque_de_stock_ne_refuse_plus_et_l_annulation_n_est_plus_proposee(m1, riz, awa):
    """Avant M-25 : 422 pour les deux comptes, et `annulation_possible` pour celui qui a le
    droit d'annuler (T104, H59)."""
    stock(m1, riz, "1")
    commande = commander(connecte(m1), awa, m1, (riz, "5"))
    vendeur = connecte(m1, droits=(LIVRER,))
    chef = connecte(m1, droits=(LIVRER, ANNULER))

    au_dela_du_stock = livrer(vendeur, commande["id"], m1, (riz, "5"))
    au_dela_du_reste = livrer(chef, commande["id"], m1, (riz, "1"))

    assert (au_dela_du_stock.status_code, au_dela_du_reste.status_code) == (201, 422)
    assert "annulation_possible" not in au_dela_du_reste.json()
    assert au_dela_du_reste.json()["lignes"][0]["manque"] is None
    assert Solde.objects.get(site=m1, article=riz).quantite == -4
    assert Livraison.objects.count() == 1 and Annulation.objects.count() == 0


# Fuite d'existence : une commande d'un autre site répond comme une inconnue (T183, T191)


def test_une_commande_d_un_autre_site_repond_comme_une_commande_inconnue(m1, m2, riz, awa):
    stock(m2, riz, "5")
    ailleurs = commander(connecte(m2), awa, m2, (riz, "2"))
    vendeur = connecte(m1)

    reponses = [
        vendeur.get(f"/api/commandes/{ailleurs['id']}"),
        vendeur.get("/api/commandes/999999"),
        livrer(vendeur, ailleurs["id"], m2, (riz, "1")),
        livrer(vendeur, 999999, m2, (riz, "1")),
        annuler_tout(vendeur, ailleurs["id"]),
        envoyer(
            vendeur, "patch", f"/commandes/{ailleurs['id']}/lignes/{riz.pk}", {"quantite": "1"}
        ),
    ]

    for reponse in reponses:
        assert (reponse.status_code, reponse.json()) == (404, {"detail": "Commande inconnue."})
    assert Livraison.objects.count() == 0 and Annulation.objects.count() == 0


def test_une_livraison_sur_un_autre_site_que_le_magasin_est_refusee(m1, m2, riz, awa):
    stock(m1, riz, "5")
    vendeur = connecte(m1, m2)
    commande = commander(vendeur, awa, m1, (riz, "2"))

    reponse = livrer(vendeur, commande["id"], m2, (riz, "1"))

    assert reponse.status_code == 422 and Livraison.objects.count() == 0


# A-17 : la référence de la commande (ADR 0019)


def avec_reference(navigateur, client, magasin, article, reference, **autres):
    corps = {
        "client": client.pk,
        "magasin": magasin.pk,
        "lignes": [{"article": article.pk, "quantite": "1"}],
        "reference": reference,
        **autres,
    }
    return envoyer(navigateur, "post", "/commandes", corps, uuid.uuid4())


def test_la_creation_porte_la_reference_bords_retires_et_la_rend_partout(m1, riz, awa):
    vendeur = connecte(m1)

    creee = avec_reference(vendeur, awa, m1, riz, "  FAC-2026-118 ")
    sans = commander(vendeur, awa, m1, (riz, "1"))
    vide = avec_reference(vendeur, awa, m1, riz, "   ")

    assert creee.status_code == 201 and creee.json()["reference"] == "FAC-2026-118"
    assert sans["reference"] is None and vide.json()["reference"] is None
    assert Commande.objects.get(pk=creee.json()["id"]).reference == "FAC-2026-118"
    lue = vendeur.get(f"/api/commandes/{creee.json()['id']}").json()
    assert lue["reference"] == "FAC-2026-118"
    liste = vendeur.get("/api/commandes").json()["elements"]
    assert {e["id"]: e["reference"] for e in liste}[creee.json()["id"]] == "FAC-2026-118"


@pytest.mark.parametrize("reference", ["x" * 51, 12, ["a"]])
def test_une_reference_trop_longue_ou_qui_n_est_pas_du_texte_est_refusee_en_422(
    m1, riz, awa, reference
):
    vendeur = connecte(m1)

    reponse = avec_reference(vendeur, awa, m1, riz, reference)

    assert reponse.status_code == 422
    assert Commande.objects.count() == 0
    # Le refus nomme le champ : l'écran le dit sous « Référence » (E-18).
    assert "reference" in reponse.json()["champs"]


def test_le_refus_de_la_reference_trop_longue_est_dit_sur_son_champ(m1, riz, awa):
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"))

    creation = avec_reference(vendeur, awa, m1, riz, "x" * 51)
    changement = envoyer(vendeur, "patch", f"/commandes/{commande['id']}", {"reference": "y" * 60})

    message = "La référence tient en 50 caractères au plus (ici 51)."
    assert creation.json()["detail"] == message
    assert creation.json()["champs"] == {"reference": message}
    assert changement.status_code == 422
    assert changement.json()["champs"] == {"reference": changement.json()["detail"]}


def test_la_reference_d_une_commande_non_figee_se_pose_se_change_et_s_efface(m1, riz, awa):
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"))
    chemin = f"/commandes/{commande['id']}"

    posee = envoyer(vendeur, "patch", chemin, {"reference": " CMD-77 "})
    changee = envoyer(vendeur, "patch", chemin, {"reference": "CMD-78"})
    effacee = envoyer(vendeur, "patch", chemin, {"reference": None})

    assert posee.status_code == 200 and posee.json()["reference"] == "CMD-77"
    assert changee.json()["reference"] == "CMD-78" and par_article(changee.json())[riz.pk]
    assert effacee.status_code == 200 and effacee.json()["reference"] is None


def test_le_corps_du_changement_exige_la_reference_et_refuse_le_reste(m1, riz, awa):
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"))
    chemin = f"/commandes/{commande['id']}"
    avec = envoyer(vendeur, "patch", chemin, {"reference": "A-1"})

    sans_champ = envoyer(vendeur, "patch", chemin, {})
    en_trop = envoyer(vendeur, "patch", chemin, {"reference": "B", "client": 1})
    longue = envoyer(vendeur, "patch", chemin, {"reference": "x" * 51})

    assert avec.status_code == 200
    assert sans_champ.status_code == 422 and en_trop.status_code == 422
    assert longue.status_code == 422
    assert Commande.objects.get(pk=commande["id"]).reference == "A-1"


def test_changer_la_reference_demande_le_droit_de_saisir_et_le_site(m1, m2, riz, awa):
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"))
    chemin = f"/commandes/{commande['id']}"

    sans_droit = envoyer(connecte(m1, droits=(LIVRER,)), "patch", chemin, {"reference": "X"})
    autre_site = envoyer(connecte(m2), "patch", chemin, {"reference": "X"})
    inconnue = envoyer(vendeur, "patch", "/commandes/999999", {"reference": "X"})

    assert sans_droit.status_code == 403
    assert autre_site.status_code == 404 and inconnue.status_code == 404
    assert Commande.objects.get(pk=commande["id"]).reference is None


def test_sur_une_commande_figee_la_reference_ne_change_que_par_le_superutilisateur(
    m1, riz, mil, awa
):
    stock(m1, riz, "5")
    vendeur = connecte(m1)
    commande = commander(vendeur, awa, m1, (riz, "3"), (mil, "2"))
    chemin = f"/commandes/{commande['id']}"
    assert envoyer(vendeur, "patch", chemin, {"reference": "AVANT"}).status_code == 200
    assert livrer(vendeur, commande["id"], m1, (riz, "1")).status_code == 201

    refus = envoyer(vendeur, "patch", chemin, {"reference": "APRES"})

    assert refus.status_code == 403
    assert refus.json()["droit"] == "superutilisateur" and "figée" in refus.json()["detail"]
    assert Commande.objects.get(pk=commande["id"]).reference == "AVANT"

    chef = Navigateur()
    chef.force_login(Utilisateur.objects.create_superuser("chef-a17"))
    accepte = envoyer(chef, "patch", chemin, {"reference": "APRES"})

    assert accepte.status_code == 200 and accepte.json()["reference"] == "APRES"
    assert accepte.json()["figee_le"] is not None
    avant_apres = JournalAudit.objects.filter(
        table_suivie="commandes_commande", objet_id=commande["id"]
    )
    dernier = avant_apres.order_by("-pk").first()
    assert dernier.avant["reference"] == "AVANT" and dernier.apres["reference"] == "APRES"


def test_la_liste_se_cherche_par_un_morceau_de_reference_sans_casse(m1, m2, riz, awa):
    vendeur = connecte(m1, m2)
    a = avec_reference(vendeur, awa, m1, riz, "FAC-2026-118").json()
    b = avec_reference(vendeur, awa, m1, riz, "fac-2026-200").json()
    c = avec_reference(vendeur, awa, m2, riz, "BL-77").json()
    avec_reference(vendeur, awa, m1, riz, None)

    def ids(requete):
        reponse = vendeur.get(f"/api/commandes?{requete}")
        assert reponse.status_code == 200
        return {e["id"] for e in reponse.json()["elements"]}

    assert ids("reference=2026") == {a["id"], b["id"]}
    assert ids("reference=FAC-2026-118") == {a["id"]}
    assert ids("reference=bl-") == {c["id"]}
    assert ids("reference=%25") == set()  # « % » est cherché tel quel, pas comme un joker
    assert ids("reference=2026&magasin=" + str(m2.pk)) == set()
    assert ids("reference=") == ids("")  # vide : pas de filtre


def test_la_recherche_par_reference_reste_dans_le_perimetre_lu(m1, m2, riz, awa):
    chef = connecte(m1, m2)
    cachee = avec_reference(chef, awa, m2, riz, "SECRET-1").json()

    voit = connecte(m1).get("/api/commandes?reference=SECRET").json()

    assert voit["elements"] == [] and voit["total"] == 0
    assert cachee["reference"] == "SECRET-1"
