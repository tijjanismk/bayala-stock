"""E-14 : l'admin de Django à l'allure de l'application.

Rendu de `/admin/` (titre et en-tête « Bayala Stock », feuille chargée), feuille
servie par `collectstatic`, et contrastes des couleurs redéfinies, calculés comme
le test d'E-1 (`frontend/src/lib/contrastes.test.ts`) : 7:1 pour le texte, 3:1
pour bords et focus (`docs/interface.md`). L'admin reste clair (T405).
"""

import re
from pathlib import Path

import pytest
from django.core.management import call_command
from django.test.utils import override_settings

BACKEND = Path(__file__).resolve().parent.parent
FEUILLE = BACKEND / "static" / "bayala" / "admin.css"
THEME_APPLICATION = BACKEND.parent / "frontend" / "src" / "index.css"

TEXTE = 7
TRAIT = 3


# --- Lecture des feuilles -----------------------------------------------------


def sans_commentaires(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def blocs(css: str) -> dict[str, str]:
    """Sélecteur (espaces réduits) → corps, pour les blocs hors `@media`."""
    css = sans_commentaires(css)
    assert "@media" not in css, "la feuille de l'admin n'a pas de bloc @media"
    return {
        " ".join(selecteur.split()): corps
        for selecteur, corps in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    }


def variables(corps: str) -> dict[str, str]:
    return {
        nom: " ".join(valeur.split())
        for nom, valeur in re.findall(r"--([\w-]+)\s*:\s*([^;]+);", corps)
    }


def resoudre(valeurs: dict[str, str], nom: str) -> str:
    valeur = valeurs[nom]
    while renvoi := re.fullmatch(r"var\(--([\w-]+)\)", valeur):
        valeur = valeurs[renvoi.group(1)]
    return valeur.lower()


SELECTEUR = ':root, html[data-theme="light"], html[data-theme="dark"]'
BLOCS = blocs(FEUILLE.read_text(encoding="utf-8"))
COULEURS = variables(BLOCS[SELECTEUR])


def jetons_application() -> set[str]:
    css = sans_commentaires(THEME_APPLICATION.read_text(encoding="utf-8"))
    racine = re.search(r"^:root\s*\{([^}]*)\}", css, flags=re.M).group(1)
    return {v.lower() for v in re.findall(r"#[0-9a-fA-F]{6}\b", racine)}


# --- Contraste (WCAG 2.2), comme frontend/src/lib/contrastes.ts ---------------


def luminance(hexa: str) -> float:
    def canal(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, v, b = (int(hexa[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(v) + 0.0722 * canal(b)


def rapport(a: str, b: str) -> float:
    claire, sombre = sorted((luminance(a), luminance(b)), reverse=True)
    return (claire + 0.05) / (sombre + 0.05)


def test_le_calcul_du_contraste_donne_les_valeurs_connues():
    assert rapport("#000000", "#ffffff") == pytest.approx(21)
    assert rapport("#ffffff", "#1a3fa8") == pytest.approx(9.05, abs=0.01)  # interface.md


# [variable de premier plan, variable de fond, minimum, où cela sert dans l'admin]
PAIRES = [
    ("body-fg", "body-bg", TEXTE, "texte courant, champs"),
    ("body-fg", "darkened-bg", TEXTE, "texte des bandeaux et pieds de formulaire"),
    ("body-fg", "selected-bg", TEXTE, "cellule choisie, calendrier"),
    ("body-fg", "selected-row", TEXTE, "ligne cochée d'une liste, modèle courant"),
    ("body-quiet-color", "body-bg", TEXTE, "aide sous un champ, texte discret"),
    ("body-quiet-color", "darkened-bg", TEXTE, "texte discret d'un bandeau"),
    ("body-quiet-color", "selected-row", TEXTE, "texte discret d'une ligne cochée"),
    ("body-medium-color", "body-bg", TEXTE, "texte des filtres"),
    ("body-loud-color", "body-bg", TEXTE, "titres"),
    ("link-fg", "body-bg", TEXTE, "lien"),
    ("link-fg", "darkened-bg", TEXTE, "lien d'un bandeau, filtre"),
    ("link-fg", "selected-row", TEXTE, "lien d'une ligne cochée, modèle courant"),
    ("link-hover-color", "body-bg", TEXTE, "lien survolé"),
    ("link-hover-color", "selected-row", TEXTE, "lien survolé d'une ligne cochée"),
    ("link-selected-fg", "body-bg", TEXTE, "filtre retenu"),
    ("header-color", "header-bg", TEXTE, "texte de l'en-tête (« Bienvenue »)"),
    ("header-link-color", "header-bg", TEXTE, "liens de l'en-tête"),
    ("header-branding-color", "header-bg", TEXTE, "nom du site"),
    ("accent", "header-bg", TEXTE, "lien du nom du site"),
    ("breadcrumbs-fg", "breadcrumbs-bg", TEXTE, "fil d'Ariane"),
    ("breadcrumbs-link-fg", "breadcrumbs-bg", TEXTE, "liens du fil d'Ariane"),
    ("header-link-color", "primary", TEXTE, "texte sur le bleu principal (sélecteur)"),
    ("primary-fg", "primary", TEXTE, "texte sur le bleu principal"),
    ("header-link-color", "secondary", TEXTE, "en-tête du calendrier"),
    ("button-fg", "button-bg", TEXTE, "bouton"),
    ("button-fg", "button-hover-bg", TEXTE, "bouton survolé"),
    ("button-fg", "default-button-bg", TEXTE, "bouton « Enregistrer »"),
    ("button-fg", "default-button-hover-bg", TEXTE, "bouton « Enregistrer » survolé"),
    ("button-fg", "close-button-bg", TEXTE, "bouton « Fermer »"),
    ("button-fg", "close-button-hover-bg", TEXTE, "bouton « Fermer » survolé"),
    ("button-fg", "delete-button-bg", TEXTE, "bouton « Supprimer »"),
    ("button-fg", "delete-button-hover-bg", TEXTE, "bouton « Supprimer » survolé"),
    ("object-tools-fg", "object-tools-bg", TEXTE, "« Ajouter », « Historique »"),
    ("object-tools-fg", "object-tools-hover-bg", TEXTE, "les mêmes, survolés"),
    ("error-fg", "body-bg", TEXTE, "erreur sous un champ"),
    ("error-fg", "message-error-bg", TEXTE, "bandeau d'erreur du formulaire"),
    ("body-fg", "accent", TEXTE, "légende du calendrier, règle de la feuille"),
    ("body-fg", "message-debug-bg", TEXTE, "message de débogage"),
    ("body-fg", "message-info-bg", TEXTE, "message d'information"),
    ("body-fg", "message-success-bg", TEXTE, "message de succès"),
    ("body-fg", "message-warning-bg", TEXTE, "message d'attention"),
    ("body-fg", "message-error-bg", TEXTE, "message d'erreur"),
    # Bords et focus
    ("border-color", "body-bg", TRAIT, "bord d'un champ"),
    ("border-color", "darkened-bg", TRAIT, "bord d'un champ sur un bandeau"),
    ("error-fg", "body-bg", TRAIT, "bord d'un champ en erreur"),
    ("focus", "body-bg", TRAIT, "contour du focus"),
    ("focus", "darkened-bg", TRAIT, "contour du focus sur un bandeau"),
    ("focus", "selected-row", TRAIT, "contour du focus sur une ligne cochée"),
    ("focus-sur-sombre", "header-bg", TRAIT, "contour du focus dans l'en-tête"),
    ("focus-sur-sombre", "breadcrumbs-bg", TRAIT, "contour du focus du fil d'Ariane"),
]


@pytest.mark.parametrize(("plan", "fond", "minimum", "usage"), PAIRES)
def test_chaque_paire_redefinie_passe_son_contraste(plan, fond, minimum, usage):
    premier, arriere = resoudre(COULEURS, plan), resoudre(COULEURS, fond)
    assert re.fullmatch(r"#[0-9a-f]{6}", premier), plan
    assert re.fullmatch(r"#[0-9a-f]{6}", arriere), fond
    assert rapport(premier, arriere) >= minimum, f"{plan} sur {fond} ({usage})"


def test_chaque_couleur_redefinie_est_un_jeton_de_l_application():
    couleurs = {
        valeur.lower() for valeur in COULEURS.values() if re.fullmatch(r"#[0-9a-fA-F]{6}", valeur)
    }
    assert len(couleurs) >= 10
    assert couleurs <= jetons_application()
    # Aucune autre couleur écrite ailleurs dans la feuille.
    ecrites = re.findall(
        r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(",
        sans_commentaires(FEUILLE.read_text(encoding="utf-8")),
    )
    assert {e.lower() for e in ecrites} <= couleurs


def test_les_variables_de_couleur_de_django_sont_toutes_redefinies():
    """Une couleur oubliée garderait la valeur de Django, en clair comme en sombre."""
    import django

    css = Path(django.__file__).parent / "contrib" / "admin" / "static" / "admin" / "css"
    django_clair = variables(blocs_django(css / "base.css"))
    django_sombre = variables(
        re.search(
            r'html\[data-theme="dark"\]\s*\{([^}]*)\}',
            (css / "dark_mode.css").read_text(encoding="utf-8"),
        ).group(1)
    )
    attendues = {
        nom
        for nom, valeur in (django_clair | django_sombre).items()
        if not nom.startswith("font-family-monospace")
    }
    assert attendues - set(COULEURS) == set()


def blocs_django(chemin: Path) -> str:
    css = sans_commentaires(chemin.read_text(encoding="utf-8"))
    return re.search(r'html\[data-theme="light"\],\s*:root\s*\{([^}]*)\}', css).group(1)


def test_l_admin_reste_clair_quel_que_soit_le_theme_demande():
    """Un seul bloc de couleurs vaut pour :root et les deux data-theme (T405) ;
    aucun autre bloc ne redéfinit une variable, et la bascule du thème est masquée."""
    assert "color-scheme: light" in BLOCS[SELECTEUR]
    autres = {sel: corps for sel, corps in BLOCS.items() if sel != SELECTEUR}
    assert all(not variables(corps) for corps in autres.values())
    assert "display: none" in autres[".theme-toggle"]


def test_la_legende_du_calendrier_prend_l_encre_et_non_le_gris_de_django():
    """Django écrit `color: #333` sur `var(--accent)` : 6,8:1 sur l'ocre, sous 7:1."""
    assert rapport("#333333", resoudre(COULEURS, "accent")) < TEXTE
    assert "color: var(--body-fg)" in BLOCS[".calendar caption, .calendarbox h2"]


# --- Rendu de l'admin ---------------------------------------------------------


@pytest.mark.django_db
def test_la_connexion_de_l_admin_dit_bayala_stock(client):
    page = client.get("/admin/login/").content.decode()
    assert re.search(r"<title>[^<]*\| Bayala Stock</title>", page)
    assert re.search(r'<div id="site-name"><a href="/admin/">Bayala Stock</a></div>', page)
    assert 'href="/static/bayala/admin.css"' in page
    assert "Django" not in re.search(r"<title>(.*?)</title>", page).group(1)


@pytest.mark.django_db
def test_l_accueil_de_l_admin_dit_bayala_stock_et_charge_la_feuille_apres_django(
    admin_client,
):
    page = admin_client.get("/admin/").content.decode()
    assert re.search(r"<title>[^<]*\| Bayala Stock</title>", page)
    assert '<a href="/admin/">Bayala Stock</a>' in page
    assert "Administration de Django" not in page
    # Chargée après dark_mode.css : à spécificité égale, elle l'emporte.
    assert page.index("admin/css/dark_mode.css") < page.index("bayala/admin.css")


def test_collectstatic_sert_la_feuille_de_l_admin(tmp_path):
    with override_settings(STATIC_ROOT=tmp_path):
        call_command("collectstatic", interactive=False, verbosity=0)
    copie = tmp_path / "bayala" / "admin.css"
    assert copie.read_bytes() == FEUILLE.read_bytes()
    # Les icônes que la feuille désigne existent là où elle les cherche.
    for icone in re.findall(r"url\(\.\./([^)]+)\)", FEUILLE.read_text(encoding="utf-8")):
        assert (tmp_path / icone).is_file(), icone
