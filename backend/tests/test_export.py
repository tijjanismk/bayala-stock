"""A-5 : mécanisme commun des rapports, le fichier `.xlsx` relu par openpyxl (T205, T208)."""

from datetime import date, datetime
from decimal import Decimal as D
from io import BytesIO
from zoneinfo import ZoneInfo

import pytest
from openpyxl import load_workbook

from metier.dates import FUSEAU
from metier.erreurs import RefusMetier
from rapports import export
from rapports.export import Colonne, classeur, en_json, telecharger

COLONNES = [
    Colonne("quand", "Date réelle", "date_heure"),
    Colonne("jour", "Jour", "jour"),
    Colonne("nom", "Article"),
    Colonne("quantite", "Quantité", "quantite"),
    Colonne("rang", "Rang", "entier"),
    Colonne("transit", "En transit", "oui_non"),
]


def relire(contenu: bytes):
    return load_workbook(BytesIO(contenu)).active


def ligne(**autres):
    base = {
        "quand": datetime(2026, 11, 3, 14, 30, tzinfo=FUSEAU),
        "jour": date(2026, 11, 3),
        "nom": "Riz 50 kg",
        "quantite": D("12.500"),
        "rang": 1,
        "transit": False,
    }
    return base | autres


def test_en_tetes_en_francais_en_gras_premiere_ligne_figee_et_filtre():
    feuille = relire(classeur("Journal des mouvements", COLONNES, [ligne()]))
    assert [c.value for c in feuille[1]] == [c.titre for c in COLONNES]
    assert all(c.font.bold for c in feuille[1])
    assert feuille.freeze_panes == "A2"
    assert feuille.auto_filter.ref == "A1:F2"
    assert feuille.title == "Journal des mouvements"


def test_quantites_en_nombres_a_trois_decimales():
    feuille = relire(classeur("R", COLONNES, [ligne(quantite=D("-0.125")), ligne()]))
    q = feuille["D2"]
    assert q.data_type == "n" and q.number_format == "0.000"
    assert D(str(q.value)) == D("-0.125")
    assert D(str(feuille["D3"].value)) == D("12.5")
    assert feuille["E2"].value == 1 and feuille["E2"].number_format == "0"


def test_dates_a_l_heure_de_bamako_sans_fuseau():
    utc = datetime(2026, 11, 3, 23, 30, tzinfo=ZoneInfo("UTC"))
    feuille = relire(classeur("R", COLONNES, [ligne(quand=utc)]))
    assert feuille["A2"].value == datetime(2026, 11, 3, 23, 30)
    assert feuille["A2"].number_format == "dd/mm/yyyy hh:mm"
    assert feuille["B2"].value == datetime(2026, 11, 3)  # openpyxl relit un jour en datetime
    assert feuille["B2"].number_format == "dd/mm/yyyy"


def test_la_conversion_suit_le_fuseau_de_bamako(monkeypatch):
    """Bamako est à UTC+0 : sans fuseau patché, un oubli de conversion passerait."""
    monkeypatch.setattr(export, "FUSEAU", ZoneInfo("Asia/Tokyo"))
    utc = datetime(2026, 11, 3, 23, 30, tzinfo=ZoneInfo("UTC"))
    feuille = relire(classeur("R", COLONNES, [ligne(quand=utc)]))
    assert feuille["A2"].value == datetime(2026, 11, 4, 8, 30)
    assert en_json({"quand": utc}, [], ["quand"])["quand"].isoformat() == (
        "2026-11-04T08:30:00+09:00"
    )


def test_un_texte_qui_commence_par_egal_reste_un_texte():
    feuille = relire(classeur("R", COLONNES, [ligne(nom='=HYPERLINK("http://x";"y")')]))
    assert feuille["C2"].data_type == "s"
    assert feuille["C2"].value == '=HYPERLINK("http://x";"y")'


def test_les_caracteres_de_controle_sont_retires():
    feuille = relire(classeur("R", COLONNES, [ligne(nom="Riz\x01\x07 blanc\x1f")]))
    assert feuille["C2"].value == "Riz blanc"


@pytest.mark.parametrize("intrus", ["\ufffe", "\uffff", "\ud800", "\udfff"])
def test_les_caracteres_refuses_par_xml_sont_retires_et_le_fichier_se_relit(intrus):
    """Relecture de A-7 : « Awa » suivi de U+FFFE donnait un fichier que `load_workbook`
    refusait (ParseError) ; une moitié isolée de paire de substitution aussi. Un émoji
    (hors du plan de base, un seul caractère en Python) reste."""
    feuille = relire(classeur("R", COLONNES, [ligne(nom=f"Awa{intrus} \U0001f600")]))
    assert feuille["C2"].value == "Awa \U0001f600"


def test_oui_non_et_cellule_vide():
    feuille = relire(classeur("R", COLONNES, [ligne(transit=True, rang=None)]))
    assert feuille["F2"].value == "oui"
    assert feuille["E2"].value is None


def test_titre_de_feuille_nettoye_et_tronque():
    feuille = relire(classeur("Rapport [x]: a/b?" + "z" * 40, COLONNES, []))
    assert len(feuille.title) <= 31 and not set("[]:*?/\\") & set(feuille.title)


def test_au_dela_du_plafond_l_export_est_refuse(monkeypatch):
    monkeypatch.setattr(export, "MAX_LIGNES", 2)
    assert relire(classeur("R", COLONNES, [ligne(), ligne()])).max_row == 3
    with pytest.raises(RefusMetier, match="réduisez la période"):
        classeur("R", COLONNES, [ligne(), ligne(), ligne()])


def test_en_json_quantites_en_chaines_et_dates_a_bamako():
    sortie = en_json(ligne(), ["quantite"], ["quand"])
    assert sortie["quantite"] == "12.500"
    assert sortie["quand"].utcoffset().total_seconds() == 0
    assert en_json({"quantite": None}, ["quantite"], [])["quantite"] is None


def test_telecharger_rend_une_piece_jointe_xlsx():
    reponse = telecharger("mouvements", "R", COLONNES, [ligne()])
    assert reponse["Content-Type"] == export.TYPE_XLSX
    assert reponse["Content-Disposition"] == 'attachment; filename="mouvements.xlsx"'
    assert relire(reponse.content).max_row == 2


def test_un_texte_trop_long_est_coupe_a_la_limite_d_une_cellule():
    feuille = relire(classeur("R", COLONNES, [ligne(nom="x" * 40_000)]))
    assert len(feuille["C2"].value) == export.MAX_CARACTERES == 32_767


def test_un_rapport_sans_ligne_garde_ses_en_tetes():
    feuille = relire(classeur("R", COLONNES, []))
    assert feuille.max_row == 1 and feuille["A1"].value == "Date réelle"
    assert feuille.auto_filter.ref == "A1:F1"
