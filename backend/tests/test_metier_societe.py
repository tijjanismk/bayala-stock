"""M-26 (ADR 0029) : le logo de la société et le droit de modifier sa fiche, sans base."""

import pytest

from metier.erreurs import RefusMetier
from metier.societe import (
    DROIT_SOCIETE,
    JPEG,
    MESSAGE_ABIME,
    MESSAGE_SVG,
    MESSAGE_TYPE,
    MESSAGE_VIDE,
    PNG,
    TAILLE_MAX_LOGO,
    controler_droit_societe,
    controler_logo,
)
from tests.images import SVG, bloc_png, jpeg, png


def refus_du_logo(contenu: bytes) -> RefusMetier:
    with pytest.raises(RefusMetier) as refus:
        controler_logo(contenu)
    assert refus.value.details == {"champ": "logo"}
    return refus.value


def test_un_png_est_accepte_avec_son_type_et_ses_dimensions():
    assert controler_logo(png(120, 40)) == (PNG, 120, 40)


@pytest.mark.parametrize("sof", [0xC0, 0xC1, 0xC2])  # base, étendu, progressif
def test_un_jpeg_est_accepte_avec_son_type_et_ses_dimensions(sof):
    assert controler_logo(jpeg(300, 90, sof=sof)) == (JPEG, 300, 90)


def test_un_logo_de_200_ko_passe_et_un_octet_de_plus_est_refuse():
    juste = png(remplissage=TAILLE_MAX_LOGO - len(png(remplissage=1)) + 1)
    assert len(juste) == TAILLE_MAX_LOGO
    assert controler_logo(juste)[0] == PNG

    trop = png(remplissage=TAILLE_MAX_LOGO)
    assert refus_du_logo(trop).message == "Le logo pèse 201 Ko : 200 Ko au plus."


def test_un_fichier_vide_est_refuse():
    assert refus_du_logo(b"").message == MESSAGE_VIDE


@pytest.mark.parametrize(
    "svg",
    [SVG, b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"\xef\xbb\xbf  \n<SVG></SVG>"],
)
def test_un_svg_est_refuse_avec_son_message(svg):
    assert refus_du_logo(svg).message == MESSAGE_SVG


@pytest.mark.parametrize(
    "contenu",
    [
        b"Ceci est un texte, pas une image.",
        b"GIF89a" + b"\x00" * 40,
        b"%PDF-1.7\n",
        b"<html><body>logo</body></html>",
        b"BM" + b"\x00" * 60,  # BMP
    ],
)
def test_un_autre_type_est_refuse(contenu):
    assert refus_du_logo(contenu).message == MESSAGE_TYPE


def test_un_faux_png_qui_n_a_que_la_signature_est_refuse():
    assert refus_du_logo(b"\x89PNG\r\n\x1a\n" + b"pas une image").message == MESSAGE_ABIME


def test_un_png_tronque_est_refuse():
    contenu = png()
    for coupe in (12, 33, len(contenu) - 12, len(contenu) - 1):
        assert refus_du_logo(contenu[:coupe]).message == MESSAGE_ABIME


@pytest.mark.parametrize("bloc", [b"IDAT", b"tEXt"])
def test_un_png_dont_les_donnees_d_un_bloc_sont_alterees_est_refuse(bloc):
    contenu = bytearray(png(remplissage=20))
    donnees = contenu.index(bloc) + 4  # premier octet des données du bloc, après son nom
    contenu[donnees] ^= 0xFF  # structure intacte, seule la somme de contrôle ne colle plus
    assert refus_du_logo(bytes(contenu)).message == MESSAGE_ABIME


@pytest.mark.parametrize(
    "suite", [b"<script>alert(1)</script>", b"\x00", png()], ids=["script", "nul", "deux-png"]
)
def test_un_png_suivi_d_octets_apres_sa_fin_est_refuse(suite):
    assert refus_du_logo(png() + suite).message == MESSAGE_ABIME


def test_un_png_sans_entete_d_image_en_premier_est_refuse():
    contenu = b"\x89PNG\r\n\x1a\n" + bloc_png(b"IDAT", b"") + bloc_png(b"IEND", b"")
    assert refus_du_logo(contenu).message == MESSAGE_ABIME


def test_un_png_sans_donnees_d_image_est_refuse():
    entete = bloc_png(b"IHDR", bytes.fromhex("00000040000000200800000000"))
    contenu = b"\x89PNG\r\n\x1a\n" + entete + bloc_png(b"IEND", b"")
    assert refus_du_logo(contenu).message == MESSAGE_ABIME


def test_un_png_a_l_entete_incoherent_est_refuse():
    entete = bloc_png(b"IHDR", bytes.fromhex("00000040000000200700000000"))  # profondeur 7
    contenu = b"\x89PNG\r\n\x1a\n" + entete + bloc_png(b"IDAT", b"") + bloc_png(b"IEND", b"")
    assert refus_du_logo(contenu).message == MESSAGE_ABIME


def test_un_faux_jpeg_qui_n_a_que_le_debut_est_refuse():
    assert refus_du_logo(b"\xff\xd8\xff" + b"pas une image\xff\xd9").message == MESSAGE_ABIME


def test_un_jpeg_tronque_est_refuse():
    contenu = jpeg()
    for coupe in (4, 20, len(contenu) - 1):
        assert refus_du_logo(contenu[:coupe]).message == MESSAGE_ABIME


def test_un_jpeg_sans_segment_de_dimensions_est_refuse():
    contenu = jpeg(sof=0xC4)  # table de Huffman à la place des dimensions
    assert refus_du_logo(contenu).message == MESSAGE_ABIME


def test_un_jpeg_dont_un_segment_deborde_du_fichier_est_refuse():
    contenu = b"\xff\xd8\xff\xe0\xff\xf0" + b"\x00" * 20 + b"\xff\xd9"
    assert refus_du_logo(contenu).message == MESSAGE_ABIME


@pytest.mark.parametrize(
    ("fabrique", "largeur", "hauteur"),
    [(png, 15, 100), (png, 100, 2001), (jpeg, 2001, 100), (jpeg, 100, 0), (png, 65535, 65535)],
)
def test_un_logo_hors_des_dimensions_est_refuse(fabrique, largeur, hauteur):
    message = refus_du_logo(fabrique(largeur, hauteur)).message
    assert message == (
        f"Le logo mesure {largeur} pixels de large sur {hauteur} de haut : chaque côté doit "
        "faire de 16 à 2 000 pixels."
    )


@pytest.mark.parametrize("cote", [16, 2000])
def test_les_bornes_des_dimensions_sont_permises(cote):
    assert controler_logo(png(cote, cote)) == (PNG, cote, cote)
    assert controler_logo(jpeg(cote, cote)) == (JPEG, cote, cote)


def test_sans_le_droit_la_fiche_est_refusee_avec_le_nom_du_droit():
    with pytest.raises(RefusMetier) as refus:
        controler_droit_societe(False)
    assert refus.value.message == "Vous n'avez pas le droit de modifier la fiche de la société."
    assert refus.value.details == {"droit": DROIT_SOCIETE}
    controler_droit_societe(True)  # avec le droit, rien n'est refusé
