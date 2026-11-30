"""E-20, ADR 0021 : l'admin ne dessine aucun signe, l'état se dit en mots.

Les colonnes oui/non (« archive », « en_transit », le statut équipe d'un compte)
disent « Oui » ou « Non » en texte, pas par une coche verte ou une croix rouge au
texte de remplacement « True » ou « False » ; la feuille de l'admin retire les
icônes des messages et reprend leur marge.
"""

import re
import uuid
from decimal import Decimal as D
from pathlib import Path

import pytest
from django.utils import timezone
from unites import unite

from referentiels.models import Article, Client, Site
from stock.models import Mouvement, Operation

FEUILLE = Path(__file__).resolve().parent.parent / "static" / "bayala" / "admin.css"


def lignes_du_tableau(page: str) -> list[list[str]]:
    """Le texte de chaque cellule de la liste (`#result_list`), sans balises."""
    tableau = re.search(r'<table id="result_list">(.*?)</table>', page, re.S).group(1)
    corps = re.search(r"<tbody>(.*?)</tbody>", tableau, re.S).group(1)
    return [
        [
            re.sub(r"<[^>]+>", "", cellule).strip()
            for cellule in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", ligne, re.S)
        ]
        for ligne in re.findall(r"<tr[^>]*>(.*?)</tr>", corps, re.S)
    ]


def sans_dessin(page: str) -> None:
    assert "icon-yes.svg" not in page
    assert "icon-no.svg" not in page
    assert "icon-unknown.svg" not in page
    assert 'alt="True"' not in page
    assert 'alt="False"' not in page


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("adresse", "colonne"),
    [
        ("/admin/referentiels/site/", "Archivée"),
        ("/admin/referentiels/article/", "Archivé"),
        ("/admin/referentiels/client/", "Archivé"),
        ("/admin/referentiels/unite/", "Archivé"),
        ("/admin/comptes/utilisateur/", "Statut équipe"),
    ],
)
def test_une_colonne_oui_non_est_dite_en_mots(admin_client, magasin, riz, adresse, colonne):
    Client.objects.create(code="C1", nom="Kiosque Coulibaly")
    Site.objects.filter(pk=magasin.pk).update(archive=True)
    page = admin_client.get(adresse).content.decode()

    assert re.search(rf"<th[^>]*>.*?{colonne}.*?</th>", page, re.S), colonne
    sans_dessin(page)
    cellules = {c for ligne in lignes_du_tableau(page) for c in ligne}
    assert cellules & {"Oui", "Non"}, adresse


@pytest.mark.django_db
def test_une_fiche_archivee_dit_oui_et_une_autre_dit_non(admin_client, magasin):
    Site.objects.create(code="M2", nom="Magasin de Bamako", nature=Site.Nature.MAGASIN)
    Site.objects.filter(pk=magasin.pk).update(archive=True)

    lignes = lignes_du_tableau(admin_client.get("/admin/referentiels/site/").content.decode())

    etat = {ligne[0]: ligne[-1] for ligne in lignes}
    assert etat == {"M1": "Oui", "M2": "Non"}


@pytest.mark.django_db
def test_le_stock_en_transit_se_dit_oui_ou_non_dans_la_liste_la_fiche_et_l_operation(
    admin_client, magasin, riz, django_user_model
):
    depot = Site.objects.create(
        code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=magasin
    )
    auteur = django_user_model.objects.create_user("awa", password="essai-local")
    op = Operation.objects.create(
        nature="entree",
        site=magasin,
        auteur=auteur,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
    )
    sur_place = Mouvement.objects.create(
        operation=op, site=magasin, article=riz, quantite=D("5"), date_reelle=op.date_reelle
    )

    liste = admin_client.get("/admin/stock/mouvement/").content.decode()
    fiche = admin_client.get(f"/admin/stock/mouvement/{sur_place.pk}/change/").content.decode()
    operation = admin_client.get(f"/admin/stock/operation/{op.pk}/change/").content.decode()

    for page in (liste, fiche, operation):
        sans_dessin(page)
    assert "Non" in {c for ligne in lignes_du_tableau(liste) for c in ligne}
    assert re.search(r"En transit.*?<div class=\"readonly\">Non</div>", fiche, re.S)
    assert re.search(r"field-en_transit_en_mots[^>]*>\s*<p>Non</p>", operation)

    # Un mouvement ne se modifie pas (insertion seule) : le transit est un second mouvement.
    Mouvement.objects.create(
        operation=op,
        site=depot,
        article=riz,
        quantite=D("2"),
        en_transit=True,
        date_reelle=op.date_reelle,
    )
    liste = admin_client.get("/admin/stock/mouvement/").content.decode()
    assert {"Oui", "Non"} <= {c for ligne in lignes_du_tableau(liste) for c in ligne}
    sans_dessin(liste)


def test_les_messages_de_l_admin_n_ont_plus_d_icone_et_gardent_leur_marge():
    css = re.sub(r"/\*.*?\*/", "", FEUILLE.read_text(encoding="utf-8"), flags=re.S)
    for niveau in ("debug", "info", "success", "warning", "error"):
        assert re.search(rf"--message-{niveau}-icon:\s*none;", css), niveau
    assert "url(" not in css
    # Django réserve 65 px à gauche pour l'icône : sans elle, le texte part à la marge du bloc.
    regle = re.search(r"ul\.messagelist li\s*\{([^}]*)\}", css).group(1)
    assert re.search(r"padding:\s*10px\s+20px", regle)
