#!/usr/bin/env bash
# Verifie tout, dans cet ordre (T13) :
#   serveur    : lint, format, migrations manquantes, migrations, check, tests ;
#   contrat    : schema OpenAPI et types TypeScript a jour (T11) ;
#   navigateur : Node 26, lint, format, tests, construction.
# Derniere ligne : "Tout est vert", ou le nom de l'etape qui a echoue (code 1).
# N'installe rien. Meme suite que scripts/verifier.ps1 ; c'est ce script que
# la CI execute. Garder ce fichier en LF (.gitattributes), sinon bash le refuse.

set -u
racine="$(cd "$(dirname "$0")/.." && pwd)" || exit 1

python="$racine/backend/.venv/bin/python"
if [ ! -x "$python" ]; then
    python="$racine/backend/.venv/Scripts/python.exe" # .venv cree sous Windows, lance depuis Git Bash
fi
if [ ! -x "$python" ]; then
    echo "Pas d'environnement dans backend/.venv : suis README.md"
    exit 1
fi
if [ ! -d "$racine/frontend/node_modules" ]; then
    echo "Pas de frontend/node_modules : suis README.md"
    exit 1
fi

echec() {
    echo ""
    echo "ECHEC : $1"
    exit 1
}

# etape <nom> <dossier> <commande...> : lance la commande dans le dossier.
etape() {
    nom="$1"
    dossier="$2"
    shift 2
    echo "== $nom =="
    (cd "$racine/$dossier" && "$@") || echec "$nom"
}

# Tailles des fichiers de contexte (.contexte-budgets) : une limite que rien ne controle finit depassee.
etape "contexte : tailles" . "$python" scripts/mesurer_contexte.py .
# Aucun emoji dans les fichiers du depot, hors docs/ (ADR 0021).
etape "aucun emoji" . "$python" scripts/sans_emoji.py .
etape "serveur : lint" backend "$python" -m ruff check .
etape "serveur : format" backend "$python" -m ruff format --check .
etape "serveur : migrations manquantes" backend "$python" manage.py makemigrations --check --dry-run
etape "serveur : migrations" backend "$python" manage.py migrate --noinput
etape "serveur : verifications du cadre" backend "$python" manage.py check
# Tests en parallele, un fichier par processus et une base par processus (ADR 0011).
etape "serveur : tests" backend "$python" -m pytest -q -n auto --dist loadfile

# Contrat d'API : regenere dans un dossier temporaire, compare aux fichiers commites.
tmp="node_modules/.tmp/contrat-api"
mkdir -p "$racine/frontend/$tmp"
etape "contrat d'API : export du schema" backend "$python" manage.py export_openapi_schema \
    --api config.api.api --indent 2 --output "../frontend/$tmp/openapi.json"
etape "contrat d'API : generation des types" frontend npx --no-install openapi-typescript \
    "$tmp/openapi.json" -o "$tmp/schema.d.ts" --silent
echo "== contrat d'API : comparaison =="
for fichier in openapi.json schema.d.ts; do
    if ! cmp -s "$racine/frontend/$tmp/$fichier" "$racine/frontend/src/api/$fichier"; then
        echo "frontend/src/api/$fichier n'est plus a jour : lance « npm run api » dans frontend/."
        echec "contrat d'API"
    fi
done

etape "navigateur : version de Node" frontend node -e \
    "const v = process.versions.node; if (v.split('.')[0] !== '26') { console.error('Node 26 attendu (ADR 0001), trouve ' + v + ' : voir README.md'); process.exit(1); }"
etape "navigateur : lint" frontend npm run --silent lint
etape "navigateur : format" frontend npm run --silent format:check
etape "navigateur : tests" frontend npm run --silent test
etape "navigateur : construction" frontend npm run --silent build

echo ""
echo "Tout est vert"
