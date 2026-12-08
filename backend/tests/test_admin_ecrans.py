"""E-41 : l'admin de Django homogène avec l'application.

Suite d'E-14 (`test_admin_allure.py`, couleurs) : en-tête comme la coque (marque,
nom du compte, « Retour à l'application », déconnexion), connexion à l'allure de
la nôtre sans rien changer à ce qu'elle envoie, feuille de forme
`bayala/admin-ecrans.css` chargée la dernière, sans couleur écrite, champs et
boutons de 44 px, messages comme nos alertes (contrastes calculés comme E-14).
"""

import re
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test.utils import override_settings
from test_admin_allure import COULEURS, TEXTE, TRAIT, rapport, resoudre, sans_commentaires

BACKEND = Path(__file__).resolve().parent.parent
FEUILLE = BACKEND / "static" / "bayala" / "admin-ecrans.css"
CSS = sans_commentaires(FEUILLE.read_text(encoding="utf-8"))
MOT_DE_PASSE = "mot de passe solide 2026"


@pytest.fixture
def awa(django_user_model):
    return django_user_model.objects.create_superuser(
        "awa", password=MOT_DE_PASSE, first_name="Awa", last_name="Traoré"
    )


@pytest.fixture
def connecte(client, awa):
    client.force_login(awa)
    return client


def entete(page: str) -> str:
    return re.search(r'<header id="header">(.*?)</header>', page, re.S).group(1)


def feuilles(page: str) -> list[str]:
    """Les feuilles de style de la page, dans l'ordre où elles se chargent."""
    return re.findall(r'<link rel="stylesheet" href="([^"]+)"', page)


def regles(css: str) -> list[tuple[str, str]]:
    """(sélecteur aux espaces réduits, corps) de chaque règle, `@media` compris."""
    return [
        (" ".join(selecteur.split()), corps)
        for selecteur, corps in re.findall(r"([^{}@]+)\{([^{}]*)\}", css)
    ]


def corps_de(morceau: str) -> list[str]:
    """Corps des règles dont le sélecteur contient `morceau`."""
    return [corps for selecteur, corps in regles(CSS) if morceau in selecteur]


# --- En-tête -------------------------------------------------------------------


@pytest.mark.django_db
def test_l_en_tete_montre_la_marque_le_nom_du_compte_et_son_identifiant(connecte):
    page = connecte.get("/admin/").content.decode()
    tete = entete(page)

    assert '<img class="marque" src="/static/bayala/marque-cerf.png" alt=""' in tete
    assert '<link rel="icon" type="image/png" href="/static/bayala/marque-cerf.png">' in page
    assert '<div id="site-name"><a href="/admin/">Bayala Stock</a></div>' in tete
    assert '<span class="libelle-administration">Administration</span>' in tete
    assert "<strong>Awa Traoré</strong>" in tete
    assert '<span class="compte-identifiant">awa</span>' in tete
    assert "Bienvenue" not in tete


@pytest.mark.django_db
def test_sans_nom_complet_l_en_tete_montre_l_identifiant(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("moussa", password="x"))
    assert "<strong>moussa</strong>" in entete(client.get("/admin/").content.decode())


@pytest.mark.django_db
@pytest.mark.parametrize(
    "adresse",
    [
        "/admin/",
        "/admin/comptes/utilisateur/",
        "/admin/referentiels/unite/add/",
    ],
)
def test_chaque_page_a_le_lien_retour_a_l_application(connecte, adresse):
    tete = entete(connecte.get(adresse).content.decode())
    assert re.search(r'<a href="/" class="retour-application">Retour à l\'application</a>', tete)
    assert "Voir le site" not in tete


@pytest.mark.django_db
def test_l_accueil_de_l_admin_montre_les_raccourcis_et_leurs_libelles(client, django_user_model):
    compte = django_user_model.objects.create_user("operateur", is_staff=True)
    client.force_login(compte)

    def raccourcis():
        page = client.get("/admin/").content.decode()
        navigation = re.search(r'<nav class="module raccourcis-application".*?</nav>', page, re.S)
        return re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', navigation.group())

    assert raccourcis() == [("/commandes", "Commandes")]

    for application, codename in (
        ("commandes", "saisir_commande"),
        ("referentiels", "importer_referentiels"),
        ("stock", "importer_stock_initial"),
    ):
        compte.user_permissions.add(
            Permission.objects.get(content_type__app_label=application, codename=codename)
        )

    assert raccourcis() == [
        ("/commandes", "Commandes"),
        ("/commandes/nouvelle", "Nouvelle commande"),
        ("/imports/articles", "Import des articles"),
        ("/imports/clients", "Import des clients"),
        ("/imports/stock-initial", "Import du stock initial"),
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("adresse", ["/admin/password_change/", "/admin/password_change/done/"])
def test_les_pages_du_mot_de_passe_gardent_l_en_tete_de_l_application(connecte, adresse):
    """Django y remplace les liens de l'en-tête (« Modifier le mot de passe / Déconnexion ») :
    les gabarits de `templates/registration/` les rendent à `base_site.html`."""
    tete = entete(connecte.get(adresse).content.decode())
    assert '<a href="/" class="retour-application">Retour à l\'application</a>' in tete
    assert "<strong>Awa Traoré</strong>" in tete
    assert '<button type="submit">Se déconnecter</button>' in tete
    assert " / " not in re.search(r'<div id="user-tools">(.*?)</div>', tete, re.S).group(1)


@pytest.mark.django_db
def test_le_changement_de_mot_de_passe_marche_comme_avant(connecte, awa):
    nouveau = "un autre mot de passe solide 2026"
    reponse = connecte.post(
        "/admin/password_change/",
        {"old_password": MOT_DE_PASSE, "new_password1": nouveau, "new_password2": nouveau},
    )
    assert reponse.status_code == 302
    assert reponse.url == "/admin/password_change/done/"
    awa.refresh_from_db()
    assert awa.check_password(nouveau)

    refus = connecte.post(
        "/admin/password_change/",
        {"old_password": "faux", "new_password1": nouveau, "new_password2": nouveau},
    )
    assert refus.status_code == 200
    assert '<p class="errornote">' in refus.content.decode()


@pytest.mark.django_db
def test_la_deconnexion_reste_un_envoi_protege_et_deconnecte(connecte):
    tete = entete(connecte.get("/admin/").content.decode())
    formulaire = re.search(r'<form id="logout-form"(.*?)</form>', tete, re.S).group(0)
    assert 'method="post"' in formulaire
    assert 'action="/admin/logout/"' in formulaire
    assert 'name="csrfmiddlewaretoken"' in formulaire
    assert '<button type="submit">Se déconnecter</button>' in formulaire
    assert 'href="/admin/password_change/">Changer le mot de passe</a>' in tete

    assert connecte.post("/admin/logout/").status_code == 200
    assert connecte.get("/admin/").status_code == 302


# --- Connexion -------------------------------------------------------------------


@pytest.mark.django_db
def test_la_connexion_a_l_allure_de_celle_de_l_application(client):
    page = client.get("/admin/login/", {"next": "/admin/"}).content.decode()

    assert '<header id="header">' not in page
    assert "admin/css/login.css" not in page
    carte = re.search(r'<div id="content-main" class="carte-connexion">(.*)', page, re.S).group(1)
    assert 'class="marque"' in carte
    assert "<h1>Connexion</h1>" in carte
    assert '<label for="id_username">Identifiant</label>' in carte
    assert '<label for="id_password">Mot de passe</label>' in carte
    assert re.search(r'<input[^>]*name="username"[^>]*autocomplete="username"', carte)
    assert re.search(r'<input[^>]*name="password"[^>]*autocomplete="current-password"', carte)
    assert '<input type="hidden" name="next" value="/">' in carte
    assert '<input type="submit" value="Se connecter">' in carte
    assert "L'administrateur vous en donne un nouveau." in carte
    assert 'href="/" class="retour-application">Retour à l\'application</a>' in carte


@pytest.mark.django_db
def test_la_connexion_de_l_admin_ouvre_l_accueil_et_garde_l_acces_admin(client, awa):
    refus = client.post("/admin/login/", {"username": "awa", "password": "faux"})
    page = refus.content.decode()
    assert refus.status_code == 200
    assert re.search(r"<title>Erreur", page)
    assert '<p class="errornote">' in page
    assert re.search(r'name="username" value="awa"', page)

    reponse = client.post(
        "/admin/login/", {"username": "awa", "password": MOT_DE_PASSE, "next": "/admin/"}
    )
    assert reponse.status_code == 302
    assert reponse.url == "/"
    assert client.get("/admin/").status_code == 200


# --- Feuille de forme ----------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "adresse",
    [
        "/admin/login/",
        "/admin/",
        "/admin/comptes/utilisateur/",
        "/admin/comptes/utilisateur/{awa}/change/",
        "/admin/referentiels/unite/add/",
    ],
)
def test_la_feuille_des_ecrans_se_charge_apres_toutes_celles_de_django(client, awa, adresse):
    if adresse != "/admin/login/":
        client.force_login(awa)
    ordre = feuilles(client.get(adresse.format(awa=awa.pk)).content.decode())

    assert ordre[-1] == "/static/bayala/admin-ecrans.css", ordre
    assert "/static/admin/css/responsive.css" in ordre
    assert ordre.index("/static/bayala/admin.css") < len(ordre) - 1


def test_la_feuille_des_ecrans_n_ecrit_aucune_couleur():
    """Toute couleur vient d'admin.css, dont test_admin_allure.py mesure chaque paire."""
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", CSS)
    for nom in re.findall(r"var\(--([\w-]+)\)", CSS):
        assert nom in COULEURS, nom
    permis = re.compile(r"var\(--[\w-]+\)|none|inherit|currentColor")
    for propriete, valeur in re.findall(
        r"(?<![\w-])(color|background|background-color|fill|stroke|accent-color)\s*:\s*([^;]+);",
        CSS,
    ):
        assert permis.fullmatch(valeur.strip()), f"{propriete}: {valeur}"


def test_les_messages_n_ont_pas_de_signe_dessine():
    assert all("url(" not in corps for corps in corps_de(".messagelist"))
    assert any("background-image: none" in corps for corps in corps_de("ul.messagelist li"))


# [variable du texte, variable du fond, minimum, où cela sert]
PAIRES = [
    ("secondary", "message-info-bg", TEXTE, "message d'information"),
    ("etat-succes", "message-success-bg", TEXTE, "message de succès"),
    ("etat-attention", "message-warning-bg", TEXTE, "message d'attention"),
    ("error-fg", "message-error-bg", TEXTE, "message d'erreur, bandeau d'erreur"),
    ("header-link-color", "secondary", TEXTE, "lien de l'en-tête survolé"),
    ("header-color", "header-bg", TEXTE, "identifiant du compte"),
    ("link-fg", "selected-bg", TEXTE, "lien d'une ligne survolée"),
    ("body-fg", "selected-bg", TEXTE, "texte d'une ligne survolée"),
    ("body-fg", "darkened-bg", TEXTE, "titre d'un bloc"),
    ("body-quiet-color", "body-bg", TEXTE, "en-têtes de colonnes, aide, texte indicatif"),
    ("body-quiet-color", "darkened-bg", TEXTE, "texte indicatif du filtre du menu"),
    ("etat-succes", "message-success-bg", TRAIT, "bord du message de succès"),
    ("etat-attention", "message-warning-bg", TRAIT, "bord du message d'attention"),
    ("secondary", "message-info-bg", TRAIT, "bord du message d'information"),
]


@pytest.mark.parametrize(("plan", "fond", "minimum", "usage"), PAIRES)
def test_chaque_paire_des_ecrans_passe_son_contraste(plan, fond, minimum, usage):
    assert rapport(resoudre(COULEURS, plan), resoudre(COULEURS, fond)) >= minimum, usage


@pytest.mark.parametrize(
    "morceau",
    [
        'input[type="text"]',
        # responsive.css les ramène à 36 px sous 1024 px : la règle préfixée l'emporte.
        '.form-row input[type="text"]',
        ".form-row select",
        'input[type="submit"]',
        "a.button",
        "#user-tools a",
        "#site-name a",
        "#searchbar",
    ],
)
def test_champs_boutons_et_liens_de_l_en_tete_font_44_px(morceau):
    assert any("min-height: 2.75rem" in corps for corps in corps_de(morceau)), morceau


def test_les_cases_a_cocher_font_24_px():
    (corps,) = corps_de('input[type="checkbox"]')
    assert "width: 1.5rem" in corps
    assert "height: 1.5rem" in corps


def test_le_texte_indicatif_prend_l_encre_douce_et_non_le_gris_du_navigateur():
    (corps,) = corps_de("::placeholder")
    assert "color: var(--body-quiet-color)" in corps
    assert "opacity: 1" in corps


def test_le_focus_reste_visible_sur_les_ecrans():
    """La feuille ne retire jamais le contour du focus d'admin.css."""
    assert "outline: none" not in CSS
    assert "outline: 0" not in CSS


# --- Message après un enregistrement ---------------------------------------------------


@pytest.mark.django_db
def test_un_enregistrement_affiche_son_message_de_succes(connecte):
    page = connecte.post(
        "/admin/referentiels/unite/add/", {"nom": "rouleau"}, follow=True
    ).content.decode()
    assert re.search(r'<ul class="messagelist">\s*<li class="success">', page)


def test_collectstatic_sert_la_feuille_des_ecrans(tmp_path):
    with override_settings(STATIC_ROOT=tmp_path):
        call_command("collectstatic", interactive=False, verbosity=0)
    assert (tmp_path / "bayala" / "admin-ecrans.css").read_bytes() == FEUILLE.read_bytes()
    assert (tmp_path / "bayala" / "marque-cerf.png").is_file()
    for chemin in re.findall(r'mask-image: url\("([^\"]+)"\)', CSS):
        assert (tmp_path / "bayala" / chemin).is_file()
