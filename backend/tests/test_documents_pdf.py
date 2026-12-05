"""A-33 (ADR 0028) : socle des PDF et bon d'une opération, sans base.

Le PDF est relu par `tests/lire_pdf.py` : taille de chaque page et texte décodé par les
tables `ToUnicode` de ReportLab. Ce qu'un test de texte ne prouve pas (l'allure, un glyphe
dessiné mais mal placé) se vérifie à l'œil, en A4 et en A5 (compte rendu d'A-33).
"""

from datetime import UTC, datetime
from io import BytesIO

import pytest
from images import png as png_de_structure
from lire_pdf import pages, plat
from PIL import Image
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph

from documents.bons import BONS, MENTION_SIGNATURE, SANS_MOUVEMENT, bon_d_operation
from documents.ecriture import date_longue, mouvement_lisible, quantite_lisible, sans_signe
from documents.pdf import POLICE, POLICE_GRASSE, SUSPENSION, Document, EnTete, fabriquer
from metier.dates import FUSEAU
from metier.quantites import PLAFOND
from stock.models import Nature

A4 = (595.2756, 841.8898)  # en points : 210 x 297 mm
A5 = (419.5276, 595.2756)  # 148 x 210 mm
MOMENT = datetime(2026, 12, 5, 14, 30, tzinfo=FUSEAU)
BAMBARA = "ɛɔɲŋƐƆƝŊ"
INSECABLE = chr(0xA0)  # espace insécable, séparateur des milliers (T1192)


def taille(page) -> tuple[float, float]:
    return (round(page.largeur, 4), round(page.hauteur, 4))


def detail(nature="livraison", lignes=None, **autres) -> dict:
    """Un détail d'opération comme `stock.api.detailler` le rend."""
    return {
        "id": 12,
        "numero": "LIV-12",
        "nature": nature,
        "site_id": 1,
        "site_code": "MAG-001",
        "site_nom": "Magasin Central",
        "auteur": "awa",
        "date_reelle": MOMENT,
        "date_saisie": MOMENT,
        "motif": "",
        "reference": "",
        "commande_numero": "CMD-4",
        "client_nom": "Boutique Diarra",
        "client_quartier": "Badalabougou",
        "lignes": [ligne()] if lignes is None else lignes,
        "remplace_numero": None,
        "remplacee_par_numero": None,
        **autres,
    }


def ligne(nom="Riz 50 kg", quantite="-12.500", site_id=1, en_transit=False, code="ART-00001"):
    return {
        "article_id": 1,
        "code": code,
        "nom": nom,
        "unite": "sac",
        "site_id": site_id,
        "quantite": quantite,
        "en_transit": en_transit,
    }


def texte_du_bon(*args, **kwargs) -> str:
    """Le texte de toutes les pages, aplati (`plat`) : une cellule coupée se relit d'un trait."""
    pdf = bon_d_operation(*args, imprime_le=MOMENT, **kwargs)
    return plat("\n".join(p.texte for p in pages(pdf)))


# Écriture des quantités et des dates


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        ("1284.500", f"1{INSECABLE}284,5"),
        ("-12.000", "-12"),
        ("-0.000", "0"),
        ("0.250", "0,25"),
        ("1000000.000", f"1{INSECABLE}000{INSECABLE}000"),
        ("007.100", "7,1"),
        ("abc", "abc"),
    ],
)
def test_une_quantite_s_ecrit_comme_a_l_ecran(valeur, attendu):
    assert quantite_lisible(valeur) == attendu


def test_le_sens_d_une_quantite_s_ecrit_en_mots_ou_se_tait():
    assert mouvement_lisible("-3.000") == "sort 3"
    assert mouvement_lisible("5.500") == "entre 5,5"
    assert sans_signe("-12.500") == sans_signe("12.500") == "12,5"


def test_la_date_s_ecrit_en_francais_a_l_heure_de_bamako():
    assert date_longue(datetime(2026, 12, 5, 14, 30, tzinfo=UTC)) == (
        "samedi 5 décembre 2026 à 14 h 30"
    )
    assert date_longue(datetime(2026, 8, 3, 7, 5, tzinfo=FUSEAU)) == "lundi 3 août 2026 à 07 h 05"


# Socle : feuille, police, en-tête, pied


def un_paragraphe(mise):
    return [Paragraph("Bonjour", mise.normal)]


@pytest.mark.parametrize(("format", "attendue"), [("a4", A4), ("a5", A5)])
def test_le_document_sort_en_a4_ou_en_a5(format, attendue):
    pdf = fabriquer(format, Document("Essai", "ESS-1"), un_paragraphe, imprime_le=MOMENT)

    assert pdf.startswith(b"%PDF-")
    assert [taille(p) for p in pages(pdf)] == [attendue]


def test_un_format_inconnu_est_refuse():
    with pytest.raises(ValueError, match="format inconnu"):
        fabriquer("a3", Document("Essai", "ESS-1"), un_paragraphe, imprime_le=MOMENT)


def test_le_meme_document_donne_le_meme_fichier():
    """`invariant` : ni date de fabrication ni identifiant aléatoire dans le fichier."""

    def faire():
        return fabriquer("a4", Document("Essai", "ESS-1"), un_paragraphe, imprime_le=MOMENT)

    assert faire() == faire()


@pytest.mark.parametrize("police", [POLICE, POLICE_GRASSE])
def test_la_police_embarquee_porte_les_lettres_du_bambara(police):
    """Sans ce glyphe, ReportLab dessinerait un carré vide (relu « \x00 », voir le témoin)."""
    face = pdfmetrics.getFont(police).face
    manquent = [c for c in BAMBARA + INSECABLE + "éèàçôœ" if ord(c) not in face.charToGlyph]

    assert manquent == []


def test_un_nom_avec_les_lettres_du_bambara_sort_lisible():
    nom = "Sɔgɔ Ɲɛmɛ ŊƐƆ"
    texte = texte_du_bon(
        detail(client_nom="Kɔnɛ Ŋaɲa", lignes=[ligne(nom=nom)], numero="ƐƆ-1"), "a5"
    )

    assert nom in texte
    assert "Client : Kɔnɛ Ŋaɲa, Badalabougou" in texte
    assert "ƐƆ-1" in texte  # en gras, dans l'en-tête
    assert "\x00" not in texte  # un glyphe absent se relit ainsi (témoin ci-dessous)


def test_temoin_un_glyphe_absent_de_la_police_se_relit_nul():
    """Le garde du test précédent sait échouer : U+4E2D, que Noto Sans n'a pas."""
    pdf = fabriquer(
        "a4",
        Document("Essai", "ESS-1"),
        lambda m: [Paragraph(chr(0x4E2D), m.normal)],
        imprime_le=MOMENT,
    )

    assert "\x00" in pages(pdf)[0].texte


def test_sans_fiche_de_societe_l_en_tete_commence_par_le_titre():
    pdf = bon_d_operation(detail(), "a4", imprime_le=MOMENT)
    premiere = pages(pdf)[0].texte.splitlines()

    assert premiere[:4] == [
        "Bon de livraison",
        "LIV-12",
        "Magasin Central (MAG-001)",
        "samedi 5 décembre 2026 à 14 h 30",
    ]
    assert "NIF" not in "\n".join(premiere)
    assert b"/Subtype /Image" not in pdf


def logo_png() -> bytes:
    tampon = BytesIO()
    Image.new("RGB", (120, 60), (20, 60, 140)).save(tampon, format="PNG")
    return tampon.getvalue()


def test_la_fiche_de_la_societe_fait_le_haut_de_chaque_page():
    societe = EnTete(
        nom="Bayala Distribution",
        adresse="Rue 310, porte 12, Bamako",
        telephone="20 22 00 00",
        nif="NIF-123",
        rccm="MA.BKO.2020.B.1",
        logo=logo_png(),
    )
    lignes = [ligne(code=f"ART-{i:05}") for i in range(80)]

    pdf = bon_d_operation(detail(lignes=lignes), "a5", imprime_le=MOMENT, entete=societe)
    lues = pages(pdf)

    assert len(lues) > 1
    for page in lues:
        assert plat(page.texte).startswith(
            "Bayala Distribution Rue 310, porte 12, Bamako Téléphone : 20 22 00 00 "
            "NIF : NIF-123, RCCM : MA.BKO.2020.B.1 Bon de livraison LIV-12"
        )
    assert b"/Subtype /Image" in pdf


def test_une_societe_sans_logo_ni_numeros_garde_son_nom():
    pdf = bon_d_operation(detail(), "a4", imprime_le=MOMENT, entete=EnTete(nom="Bayala"))
    texte = pages(pdf)[0].texte

    assert texte.splitlines()[:2] == ["Bayala", "Bon de livraison"]
    assert "NIF" not in texte and "Téléphone" not in texte
    assert b"/Subtype /Image" not in pdf


def test_chaque_page_dit_page_x_sur_y_et_repete_l_en_tete_et_les_titres_des_colonnes():
    lignes = [ligne(code=f"ART-{i:05}", quantite=f"-{i}.250") for i in range(1, 121)]

    lues = pages(bon_d_operation(detail(lignes=lignes), "a5", imprime_le=MOMENT))

    total = len(lues)
    assert total >= 3
    for rang, page in enumerate(lues, start=1):
        assert taille(page) == A5
        assert page.texte.splitlines()[:2] == ["Bon de livraison", "LIV-12"]
        if "ART-" in page.texte:  # les signatures peuvent finir seules sur la dernière page
            assert "Article Code Quantité livrée Unité" in plat(page.texte)  # titres répétés
        assert page.texte.splitlines()[-2:] == [
            "LIV-12, imprimé le 05/12/2026 à 14 h 30",
            f"Page {rang} sur {total}",
        ]
    tout = plat("\n".join(p.texte for p in lues))
    assert all(f"ART-{i:05} {i},25 sac" in tout for i in range(1, 121))  # aucune ligne perdue
    assert MENTION_SIGNATURE in lues[-1].texte


# Bon d'une opération : chaque nature


def test_chaque_nature_d_operation_a_un_bon():
    """Une nature neuve sans bon ferait un 500 (`BONS[nature]`) : ce test tombe avant."""
    assert set(BONS) == set(Nature.values)


@pytest.mark.parametrize("nature", Nature.values)
def test_chaque_nature_a_son_bon_son_titre_et_ses_signatures(nature):
    bon = BONS[nature]

    texte = texte_du_bon(detail(nature=nature), "a4")

    assert texte.startswith(f"{bon.titre} LIV-12 ")
    assert all(f"{mot} {MENTION_SIGNATURE}" in texte for mot in bon.signatures)


def test_le_bon_de_livraison_dit_les_quantites_livrees_sans_signe():
    texte = texte_du_bon(detail(lignes=[ligne(quantite="-1284.750")]), "a4")

    assert "Article Code Quantité livrée Unité" in texte
    # L'espace insécable ne coupe pas la ligne ; ReportLab l'écrit ensuite en espace simple.
    assert "Riz 50 kg ART-00001 1 284,75 sac" in texte
    assert " -" not in texte and "sort" not in texte


def test_une_correction_garde_les_mots_de_l_ecran():
    lignes = [ligne(quantite="-1.500"), ligne(nom="Sucre", code="ART-00002", quantite="3.000")]

    texte = texte_du_bon(detail(nature="correction", lignes=lignes, motif="Sac percé"), "a4")

    assert "Article Code Mouvement Unité" in texte
    assert "ART-00001 sort 1,5 sac" in texte and "ART-00002 entre 3 sac" in texte
    assert "Motif : Sac percé" in texte


def test_un_envoi_dit_le_site_de_chaque_ligne_et_jamais_transit():
    lignes = [ligne(quantite="-3.000"), ligne(quantite="3.000", site_id=2, en_transit=True)]

    texte = texte_du_bon(
        detail(nature="envoi", lignes=lignes),
        "a4",
        noms_des_sites={2: "Entrepôt Sud (DEP-002)"},
    )

    assert "Article Code Site Mouvement Unité" in texte
    assert "ART-00001 Magasin Central (MAG-001) sort 3 sac" in texte
    assert "ART-00001 Entrepôt Sud (DEP-002) ne change pas le stock entre 3 sac" in texte
    assert "transit" not in texte  # E-48 : le mot ne s'écrit plus


def test_une_annulation_dit_qu_elle_ne_deplace_aucune_marchandise():
    texte = texte_du_bon(detail(nature="annulation", lignes=[], motif="Client parti"), "a4")

    assert texte.count(SANS_MOUVEMENT) == 1
    assert "Commande : CMD-4" in texte and "Motif : Client parti" in texte


def test_une_operation_sans_ligne_le_dit():
    assert "Aucun article." in texte_du_bon(detail(nature="entree", lignes=[]), "a4")


def test_un_document_remplace_le_dit_sous_l_en_tete():
    remplace = texte_du_bon(detail(remplacee_par_numero="LIV-15"), "a4")
    corrige = texte_du_bon(detail(remplace_numero="LIV-9"), "a4")

    assert "Document remplacé par LIV-15 : ce bon n'est plus valable." in remplace
    assert "Remplace LIV-9." in corrige
    assert "remplacé" not in corrige


def test_une_saisie_n_est_jamais_lue_comme_un_balisage():
    texte = texte_du_bon(
        detail(client_nom="Diarra <b>& fils</b>", reference="<font size=40>"), "a4"
    )

    assert "Client : Diarra <b>& fils</b>, Badalabougou" in texte
    assert "Référence : <font size=40>" in texte


def test_un_motif_tres_long_passe_d_une_page_a_l_autre():
    """Un bloc plus haut qu'une page ferait échouer la mise en page (`LayoutError`)."""
    motif = "Sacs mouillés pendant le transport. " * 400

    pdf = bon_d_operation(detail(nature="correction", motif=motif), "a5", imprime_le=MOMENT)

    assert len(pages(pdf)) > 1


@pytest.mark.parametrize("format", ["a4", "a5"])
@pytest.mark.parametrize(("nature", "site_id"), [("livraison", 1), ("livraison", 2), ("envoi", 2)])
@pytest.mark.parametrize("valeur", [f"-{PLAFOND}", "-10000000.250", "-999999999.990"])
@pytest.mark.parametrize("code", ["ART-00001", "IMPORT-FOURNISSEUR-2026-00042"])
def test_un_grand_nombre_et_un_code_tiennent_sur_une_ligne(format, nature, site_id, valeur, code):
    """Jusqu'au plafond d'une quantité, en A4 et en A5, avec et sans la colonne « Site » : le
    nombre, le code d'article (30 caractères au plus) et l'unité sont chacun une ligne du texte
    relu (pas `plat`, qui recollerait deux morceaux)."""
    bon = BONS[nature]
    ecrit = sans_signe(valeur) if bon.sens_unique else mouvement_lisible(valeur)
    lignes = [{**ligne(quantite=valeur, site_id=site_id, code=code), "unite": "kilogramme"}]

    pdf = bon_d_operation(
        detail(nature=nature, lignes=lignes), format, imprime_le=MOMENT, noms_des_sites={2: "B"}
    )
    texte = pages(pdf)[0].texte

    assert ("Site" in texte.splitlines()) == (site_id == 2)
    assert ecrit.replace(INSECABLE, " ") in texte.splitlines()  # l'insécable se relit en espace
    assert "kilogramme" in texte.splitlines() and "Article" in texte.splitlines()
    # A5, colonne « Site », code de 30 caractères : tout ne tient pas, seul le code se coupe.
    if not (format == "a5" and site_id == 2 and len(code) > 20):
        assert code in texte.splitlines()


def test_un_site_sans_nom_se_dit_comme_a_l_ecran():
    lignes = [ligne(quantite="-3.000"), ligne(quantite="3.000", site_id=7, en_transit=True)]

    texte = texte_du_bon(detail(nature="envoi", lignes=lignes), "a4")

    assert "Site n° 7 ne change pas le stock entre 3 sac" in texte


# En-tête de la société : logo qui ne se décode pas, textes très longs (M-26, T1212, T1213)


def test_un_logo_qui_ne_se_decode_pas_laisse_sortir_le_bon_sans_lui():
    """Un PNG dont la structure passe le contrôle de M-26 mais dont l'image ne se décode pas."""
    societe = EnTete(nom="Bayala", logo=png_de_structure())

    pdf = bon_d_operation(detail(), "a5", imprime_le=MOMENT, entete=societe)

    assert b"/Subtype /Image" not in pdf
    assert pages(pdf)[0].texte.splitlines()[:2] == ["Bayala", "Bon de livraison"]


@pytest.mark.parametrize("format", ["a4", "a5"])
def test_un_nom_et_une_adresse_tres_longs_sont_coupes_proprement(format):
    """Au plus long que la fiche accepte (nom 200, adresse 300, NIF 30, RCCM 50) : chaque
    texte de l'en-tête tient sur ses lignes et finit par « … » ; le tableau garde sa place."""
    societe = EnTete(
        nom=("Bayala Distribution " * 10)[:200],
        adresse=("Rue 310, porte 12, Badalabougou " * 10)[:300],
        telephone="7" * 30,
        nif="N" * 30,
        rccm="R" * 50,
        logo=logo_png(),
    )

    pdf = bon_d_operation(detail(), format, imprime_le=MOMENT, entete=societe)
    lues = pages(pdf)

    assert len(lues) == 1
    haut = lues[0].texte.split("Bon de livraison")[0]
    assert haut.count(SUSPENSION) >= 2  # le nom et l'adresse
    assert len(haut.splitlines()) <= 2 + 2 + 1 + 2  # nom, adresse, téléphone, NIF et RCCM
    assert "Riz 50 kg ART-00001 12,5 sac" in plat(lues[0].texte)


def test_un_texte_court_n_est_jamais_coupe():
    texte = pages(bon_d_operation(detail(), "a5", imprime_le=MOMENT, entete=EnTete(nom="Bayala")))

    assert SUSPENSION not in texte[0].texte
