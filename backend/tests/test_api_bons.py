"""A-33 (ADR 0028) : `GET /api/operations/{id}.pdf?format=a4|a5`, le bon d'une opération.

Mêmes droits et mêmes sites que la lecture de l'opération (`operation_lisible`) ; le bon se
fabrique depuis le même détail. Le PDF est relu par `tests/lire_pdf.py`.
"""

import uuid
from io import BytesIO

import pytest
from django.test import Client as Navigateur
from django.utils import timezone
from images import png as png_de_structure
from lire_pdf import pages, plat
from PIL import Image

from commandes.livraisons import livrer
from commandes.services import LigneDemandee, creer_commande
from documents.pdf import SUSPENSION
from metier import documents as documents_metier
from referentiels.models import Article, Client, Site
from referentiels.services import enregistrer_societe, poser_logo
from stock.entrees import saisir_entree
from tests.test_api_stock import a, compte, connecte, correction, entree, envoi

pytestmark = pytest.mark.django_db

A4 = (595.2756, 841.8898)
A5 = (419.5276, 595.2756)


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="DEP1", nom="Entrepôt 1", nature="depot", magasin=magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def chef():
    from comptes.models import Utilisateur

    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def livraison(chef, magasin):
    """Une livraison de 12,5 sacs de « Kɔnɛ ŋɔ » à « Ɲɛmɛ Diarra », qui a un téléphone."""
    article = Article.objects.create(code="KON", nom="Kɔnɛ ŋɔ ƐƆƝŊ")
    client = Client.objects.create(nom="Ɲɛmɛ Diarra", telephone="76 11 22 33", quartier="Bozola")
    maintenant = timezone.now()
    commande = creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=maintenant,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite="12.5")],
    ).commande
    saisir_entree(
        chef, site=magasin, date_reelle=maintenant, cle=uuid.uuid4(), lignes=[(article.pk, "20")]
    )
    return livrer(
        chef,
        commande,
        site=magasin,
        date_reelle=maintenant,
        cle=uuid.uuid4(),
        lignes=[(article.pk, "12.5")],
    ).livraison


def bon(navigateur, operation_id, **parametres):
    return navigateur.get(f"/api/operations/{operation_id}.pdf", parametres)


def taille(page):
    return (round(page.largeur, 4), round(page.hauteur, 4))


def test_le_bon_de_livraison_sort_en_a4_avec_ses_lignes_et_ses_quantites_exactes(
    livraison, magasin
):
    operation = livraison.operation

    reponse = bon(connecte(compte(magasin)), operation.pk)

    assert reponse.status_code == 200
    assert reponse["Content-Type"] == "application/pdf"
    assert reponse["Content-Disposition"] == f'inline; filename="LIV-{operation.pk}.pdf"'
    assert reponse["Cache-Control"] == "private, no-store"  # un bon change s'il est remplacé
    lues = pages(reponse.content)
    assert [taille(p) for p in lues] == [A4]
    texte = plat(lues[0].texte)
    assert texte.startswith(f"Bon de livraison LIV-{operation.pk} Magasin 1 (MAG1) ")
    assert f"Commande : CMD-{livraison.commande.pk}" in texte
    assert "Client : Ɲɛmɛ Diarra, Bozola" in texte
    assert "Article Code Quantité livrée Unité Kɔnɛ ŋɔ ƐƆƝŊ KON 12,5 pièce" in texte
    assert "Remis par Nom, date et signature Reçu par le client" in texte
    assert "76 11 22 33" not in texte  # jamais le téléphone du client (T215)


def test_le_bon_sort_en_a5_quand_on_le_demande(livraison, magasin):
    reponse = bon(connecte(compte(magasin)), livraison.operation.pk, format="a5")

    assert reponse.status_code == 200
    lues = pages(reponse.content)
    assert [taille(p) for p in lues] == [A5]
    texte = plat(lues[0].texte)
    assert texte.startswith(f"Bon de livraison LIV-{livraison.operation.pk} Magasin 1 (MAG1) ")
    assert "Kɔnɛ ŋɔ ƐƆƝŊ KON 12,5 pièce" in texte
    assert "Client : Ɲɛmɛ Diarra, Bozola" in texte


@pytest.mark.parametrize("format", ["a3", "A4", "", "lettre"])
def test_un_autre_format_est_refuse(livraison, magasin, format):
    reponse = bon(connecte(compte(magasin)), livraison.operation.pk, format=format)

    assert reponse.status_code == 422
    assert "format" in reponse.json()["champs"]


def test_un_bon_d_un_site_interdit_est_refuse_comme_sa_lecture(chef, magasin, depot, riz):
    autre = Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")
    operation = entree(chef, magasin, a(1), riz, "10")
    navigateur = connecte(compte(autre))

    pdf = bon(navigateur, operation.pk)
    lecture = navigateur.get(f"/api/operations/{operation.pk}")
    inconnu = bon(navigateur, 999999)

    assert (pdf.status_code, lecture.status_code, inconnu.status_code) == (404, 404, 404)
    assert pdf.json() == lecture.json() == inconnu.json() == {"detail": "Opération inconnue."}


def test_voir_stock_tous_sites_ne_donne_pas_le_bon(chef, magasin, depot, riz):
    operation = entree(chef, magasin, a(1), riz, "10")
    utilisateur = compte(depot, droits=["comptes.voir_stock_tous_sites"])

    assert bon(connecte(utilisateur), operation.pk).status_code == 404


def test_sans_session_le_bon_est_refuse(chef, magasin, riz):
    operation = entree(chef, magasin, a(1), riz, "10")

    assert bon(Navigateur(), operation.pk).status_code == 401


def test_l_envoi_se_lit_par_la_destination_avec_le_nom_de_chaque_site(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    operation = envoi(chef, magasin, depot, a(2), riz, "3")

    reponse = bon(connecte(compte(depot)), operation.pk)

    assert reponse.status_code == 200
    texte = plat(pages(reponse.content)[0].texte)
    assert texte.startswith(f"Bon d'envoi ENV-{operation.pk} Magasin 1 (MAG1) ")
    assert "RIZ Magasin 1 (MAG1) sort 3 pièce" in texte
    assert "RIZ Entrepôt 1 (DEP1) ne change pas le stock entre 3 pièce" in texte
    assert "transit" not in texte


def test_le_bon_de_correction_dit_le_motif_et_le_mouvement(chef, magasin, riz):
    entree(chef, magasin, a(1), riz, "10")
    operation = correction(chef, magasin, a(2), riz, "-1.5", motif="Sac percé")

    texte = plat(pages(bon(connecte(compte(magasin)), operation.pk).content)[0].texte)

    assert texte.startswith(f"Bon de correction COR-{operation.pk} ")
    assert "Saisi par : chef" in texte and "Motif : Sac percé" in texte
    assert "RIZ sort 1,5 pièce" in texte


def test_l_origine_qui_ne_lit_pas_la_destination_lit_site_n(chef, magasin, riz):
    """Les noms des autres sites passent par le filtre central, comme à l'écran (T1211)."""
    loin = Site.objects.create(code="MAG9", nom="Magasin Lointain", nature="magasin")
    entree(chef, magasin, a(1), riz, "10")
    operation = envoi(chef, magasin, loin, a(2), riz, "3")

    texte = plat(pages(bon(connecte(compte(magasin)), operation.pk).content)[0].texte)

    assert f"RIZ Site n° {loin.pk} ne change pas le stock entre 3 pièce" in texte
    assert "Lointain" not in texte


def trois_lignes(chef, magasin):
    articles = [Article.objects.create(code=f"A{i}", nom=f"Article {i}") for i in range(3)]
    return saisir_entree(
        chef,
        site=magasin,
        date_reelle=a(1),
        cle=uuid.uuid4(),
        lignes=[(article.pk, "1") for article in articles],
        maintenant=a(1),
    ).operation


def test_un_bon_au_dela_du_plafond_est_refuse_avec_ce_qu_il_faut_faire(chef, magasin, monkeypatch):
    """Le plafond (5 000, `test_metier_documents.py`) est baissé à 2 puis à 3 : la route le lit."""
    operation = trois_lignes(chef, magasin)
    navigateur = connecte(compte(magasin))

    monkeypatch.setattr(documents_metier, "MAX_LIGNES_PDF", 2)
    refus = bon(navigateur, operation.pk)
    monkeypatch.setattr(documents_metier, "MAX_LIGNES_PDF", 3)
    accepte = bon(navigateur, operation.pk)

    assert refus.status_code == 422
    assert refus.json()["detail"] == documents_metier.MESSAGE_BON_TROP_LONG
    assert accepte.status_code == 200


# En-tête de la société (M-26, ADR 0029)


def image(format_pillow: str) -> bytes:
    """Un logo qui se décode vraiment (ceux de `tests/images.py` ne se décodent pas)."""
    tampon = BytesIO()
    Image.new("RGB", (120, 60), (29, 78, 216)).save(tampon, format=format_pillow)
    return tampon.getvalue()


def fiche(chef, logo: bytes | None = None, **champs):
    valeurs = {
        "nom": "Bayala Distribution",
        "adresse": "Rue 310, porte 12, Bamako",
        "telephone": "20 22 00 00",
        "nif": "084123456X",
        "rccm": "MA.BKO.2020.B.1234",
        **champs,
    }
    enregistrer_societe(chef, **valeurs)
    if logo is not None:
        poser_logo(chef, logo)


@pytest.mark.parametrize("format_pillow", ["PNG", "JPEG"])
def test_le_bon_porte_la_fiche_complete_de_la_societe(chef, magasin, riz, format_pillow):
    fiche(chef, image(format_pillow))
    operation = entree(chef, magasin, a(1), riz, "10")

    reponse = bon(connecte(compte(magasin)), operation.pk, format="a5")

    assert reponse.status_code == 200
    assert b"/Subtype /Image" in reponse.content
    texte = plat(pages(reponse.content)[0].texte)
    assert texte.startswith(
        "Bayala Distribution Rue 310, porte 12, Bamako Téléphone : 20 22 00 00 "
        f"NIF : 084123456X, RCCM : MA.BKO.2020.B.1234 Bon d'entrée ENT-{operation.pk} "
    )


def test_sans_fiche_le_bon_commence_par_son_titre(chef, magasin, riz):
    operation = entree(chef, magasin, a(1), riz, "10")

    texte = plat(pages(bon(connecte(compte(magasin)), operation.pk).content)[0].texte)

    assert texte.startswith(f"Bon d'entrée ENT-{operation.pk} ")


def test_un_logo_accepte_mais_indecodable_ne_fait_pas_de_500(chef, magasin, riz):
    """`tests/images.png()` passe le contrôle de M-26 (structure) sans se décoder (image)."""
    fiche(chef, png_de_structure())
    operation = entree(chef, magasin, a(1), riz, "10")

    reponse = bon(connecte(compte(magasin)), operation.pk)

    assert reponse.status_code == 200
    assert b"/Subtype /Image" not in reponse.content
    assert plat(pages(reponse.content)[0].texte).startswith("Bayala Distribution ")


@pytest.mark.parametrize("format", ["a4", "a5"])
def test_une_fiche_aux_textes_les_plus_longs_ne_fait_pas_de_500(chef, magasin, riz, format):
    fiche(
        chef,
        image("PNG"),
        nom=("Bayala Distribution " * 10)[:200],
        adresse=("Rue 310, porte 12, Badalabougou " * 10)[:300],
        telephone="7" * 30,
        nif="N" * 30,
        rccm="R" * 50,
    )
    operation = entree(chef, magasin, a(1), riz, "10")

    reponse = bon(connecte(compte(magasin)), operation.pk, format=format)

    assert reponse.status_code == 200
    texte = plat(pages(reponse.content)[0].texte)
    assert SUSPENSION in texte and "RIZ 10 pièce" in texte
