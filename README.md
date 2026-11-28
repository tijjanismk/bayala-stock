# Bayala Stock

Outil interne web qui suit la marchandise d'un grossiste de Bamako : entrées,
commandes, livraisons, retours, transferts et corrections, site par site, avec
une traçabilité complète. Django 6.1 + django-ninja sur PostgreSQL 18 ; React
19 + TypeScript + Vite + Tailwind + shadcn/ui.

- Périmètre : [docs/cadrage.md](docs/cadrage.md)
- Stack et pourquoi : [docs/adr/0001-choix-du-stack.md](docs/adr/0001-choix-du-stack.md)
- Règles et vocabulaire : [CONTEXT.md](CONTEXT.md) ; consignes pour l'assistant : [CLAUDE.md](CLAUDE.md)
- Où on en est : [docs/plan/en-cours.md](docs/plan/en-cours.md)

## Installer et lancer en dix minutes

Prérequis : Python 3.14, uv 0.13, PostgreSQL 18 en service local (pas de
Docker), Node 26 LTS, git.

1. La base de développement, une fois. Le mot de passe du compte `postgres`
   est demandé :

   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h localhost -U postgres -c "CREATE ROLE bayala_stock LOGIN PASSWORD 'bayala_stock' CREATEDB;" -c "CREATE DATABASE bayala_stock OWNER bayala_stock;"
   ```

   Sous Linux : les deux mêmes ordres avec `sudo -u postgres psql -c "…"`.
   Le droit `CREATEDB` sert à la base de test, que pytest crée et détruit.
2. Les environnements, aux versions verrouillées : `uv sync` dans `backend/`,
   puis `npm ci` dans `frontend/`.
3. Vérifier, depuis la racine : `scripts/verifier.ps1` (Windows) ou
   `bash scripts/verifier.sh`. La dernière ligne doit être « Tout est vert ».
   Pendant le développement, `uv run pytest -n auto --dist loadfile -m "not lent"` dans `backend/`
   écarte les tests lents (plusieurs connexions, gros volume) ; `verifier` et
   la CI les jouent toujours (T122).
4. Lancer, dans deux terminaux :
   - dans `backend/` : `uv run python manage.py runserver` (API sur le port 8000) ;
   - dans `frontend/` : `npm run dev`, puis ouvrir http://localhost:5173.

   La page affiche « Serveur et base en ligne », et
   http://localhost:5173/api/sante répond `{"etat": "ok"}`. Pour l'admin :
   `uv run python manage.py createsuperuser` dans `backend/`, puis
   http://localhost:5173/admin/.

## Réglages par l'environnement

| Variable | Rôle | Défaut (développement seulement) |
|---|---|---|
| `BAYALA_SECRET_KEY` | clé secrète de Django | `django-insecure-developpement-seulement` |
| `BAYALA_DEBUG` | `1` en développement, `0` en production ; toute autre valeur est refusée | `1` |
| `BAYALA_ALLOWED_HOSTS` | noms d'hôte servis, séparés par des virgules | `localhost,127.0.0.1` |
| `BAYALA_DB_NAME` | base PostgreSQL | `bayala_stock` |
| `BAYALA_DB_USER` | rôle PostgreSQL | `bayala_stock` |
| `BAYALA_DB_PASSWORD` | mot de passe du rôle | `bayala_stock` |
| `BAYALA_DB_HOST` | hôte PostgreSQL | `localhost` |
| `BAYALA_DB_PORT` | port PostgreSQL | `5432` |
| `BAYALA_DOSSIER_IMPORTS` | dossier où le serveur garde les fichiers importés, sous leur empreinte ; à sauvegarder | `backend/fichiers_importes` |

En production, chaque variable est fixée et `manage.py check --deploy` passe
sans avertissement. La mise en production (service, sauvegarde,
restauration, mise à jour) sera décrite dans [docs/exploitation.md](docs/exploitation.md),
qui donne déjà la répétition générale et la liste du jour J (I-4).
