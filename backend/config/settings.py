"""Réglages de Bayala Stock.

Tout réglage vient de l'environnement, préfixe BAYALA_ (T4). Les valeurs par
défaut sont celles du développement ; la production les remplace toutes et
doit passer « manage.py check --deploy ». Liste des variables : README.md.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def lire(nom: str, defaut: str) -> str:
    return os.environ.get(f"BAYALA_{nom}", defaut)


def lire_booleen(nom: str, defaut: str) -> bool:
    valeur = lire(nom, defaut)
    if valeur not in ("0", "1"):
        raise ImproperlyConfigured(f"BAYALA_{nom} vaut « {valeur} » : attendu 0 ou 1.")
    return valeur == "1"


SECRET_KEY = lire("SECRET_KEY", "django-insecure-developpement-seulement")
DEBUG = lire_booleen("DEBUG", "1")
ALLOWED_HOSTS = [h.strip() for h in lire("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "ninja",
    "comptes",
    "referentiels",
    "stock",
    "audit",
    "commandes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "audit.middleware.AuteurMiddleware",  # juste après l'authentification (ADR 0005, T61)
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Gabarits du projet avant ceux des applications : `admin/base_site.html` (E-14).
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": lire("DB_NAME", "bayala_stock"),
        "USER": lire("DB_USER", "bayala_stock"),
        "PASSWORD": lire("DB_PASSWORD", "bayala_stock"),
        "HOST": lire("DB_HOST", "localhost"),
        "PORT": lire("DB_PORT", "5432"),
    }
}

# Comptes (T3) et mots de passe en Argon2 (T6, ADR 0001).
AUTH_USER_MODEL = "comptes.Utilisateur"
# Limite d'essais de connexion, pour l'API et /admin (ADR 0012).
AUTHENTICATION_BACKENDS = ["comptes.connexion.AuthentificationLimitee"]
# Une session dure 24 h depuis la connexion, sans se prolonger à chaque requête (ADR 0010, T158).
SESSION_COOKIE_AGE = 24 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = False
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Bamako"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# Feuilles du projet, dont celle de l'admin (E-14) ; STATIC_ROOT attend le déploiement.
STATICFILES_DIRS = [BASE_DIR / "static"]

# Fichiers importés (I-1) : gardés sous leur empreinte SHA-256, jamais sous le nom envoyé.
# Hors de git ; la production le règle (D-2) et le sauvegarde (D-3) (T350).
DOSSIER_IMPORTS = Path(lire("DOSSIER_IMPORTS", str(BASE_DIR / "fichiers_importes")))
