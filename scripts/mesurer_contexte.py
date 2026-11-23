#!/usr/bin/env python3
"""Mesure les fichiers de contexte du dépôt. LECTURE SEULE. Étape de verifier.

Copie du script du skill `contexte`, avec une limite de longueur par ligne en
plus : un fichier d'état de 13 lignes de 4 000 caractères passait la limite en
lignes tout en pesant autant que 250 lignes (constat du 2026-11-23).

Pour chaque fichier de contexte : lignes, plus longue ligne, poids approximatif
en tokens (caractères / 4, un ordre de grandeur), limites, verdict. Sort avec le
code 1 si un fichier dépasse une limite, 0 sinon.

Budgets : `.contexte-budgets` à la racine, une règle par ligne :
    CLAUDE.md = 60 / 120     # 60 lignes au plus, 120 caractères par ligne au plus
    docs/adr/*.md = 250      # 250 lignes, sans limite de largeur
    docs/plan/journal.md = 0 # 0 : historique, pas de limite, jamais chargé d'office
Le premier motif qui correspond l'emporte.
"""

import fnmatch
import sys
from pathlib import Path

# (motif, lignes, caractères par ligne) : valeurs du skill, après celles du projet.
DEFAUTS = [
    ("CLAUDE.md", 60, None),
    ("CONTEXT.md", 120, None),
    ("docs/plan/en-cours.md", 20, None),
    ("docs/adr/*.md", 80, None),
]


def budgets_du_projet(racine):
    fichier, regles = racine / ".contexte-budgets", []
    if not fichier.is_file():
        return regles
    for no, brute in enumerate(fichier.read_text(encoding="utf-8").splitlines(), 1):
        ligne = brute.split("#", 1)[0].strip()
        if not ligne:
            continue
        motif, _, valeur = ligne.partition("=")
        lignes, _, largeur = valeur.partition("/")
        if not lignes.strip().isdigit() or (largeur and not largeur.strip().isdigit()):
            print(f".contexte-budgets, ligne {no} : « {brute.strip()} » n'est pas "
                  "« motif = lignes » ni « motif = lignes / caractères ».")
            sys.exit(2)
        regles.append((motif.strip().replace("\\", "/"), int(lignes),
                       int(largeur) if largeur.strip() else None))
    return regles


def fichiers(racine, regles):
    vus = {}
    for motif, _, _ in regles:
        for chemin in sorted(racine.glob(motif)):
            if chemin.is_file():
                vus.setdefault(chemin.relative_to(racine).as_posix(), chemin)
    return vus


def regle_de(rel, regles):
    for motif, lignes, largeur in regles:
        if fnmatch.fnmatchcase(rel, motif):
            return lignes, largeur
    return None, None


def main():
    racine = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    if not racine.is_dir():
        print(f"Dossier introuvable : {racine}")
        return 2

    regles = budgets_du_projet(racine) + DEFAUTS
    table, depassements, total = [], 0, 0
    for rel, chemin in fichiers(racine, regles).items():
        texte = chemin.read_text(encoding="utf-8", errors="replace")
        contenu = texte.splitlines()
        lignes, jetons = len(contenu), round(len(texte) / 4)
        plus_longue = max((len(ligne) for ligne in contenu), default=0)
        limite, largeur = regle_de(rel, regles)
        fautes = []
        if limite and lignes > limite:
            fautes.append(f"{lignes} lignes > {limite}")
        if limite and largeur and plus_longue > largeur:
            fautes.append(f"une ligne de {plus_longue} car. > {largeur}")
        if limite == 0:
            verdict = "historique (jamais chargé)"
        elif fautes:
            verdict, depassements = "DÉPASSE : " + ", ".join(fautes), depassements + 1
            total += jetons
        else:
            verdict, total = "ok", total + jetons
        borne = "-" if limite is None else (f"{limite}/{largeur}" if largeur else str(limite))
        table.append((jetons, rel, lignes, plus_longue, borne, verdict))

    if not table:
        print(f"Aucun fichier de contexte connu sous {racine}.")
        return 0

    l = max(len(r[1]) for r in table)
    print(f"{'fichier':<{l}}  lignes  max car.   limite  ~tokens  verdict")
    for jetons, rel, lignes, plus_longue, borne, verdict in sorted(table, reverse=True):
        print(f"{rel:<{l}}  {lignes:>6}  {plus_longue:>8}  {borne:>7}  {jetons:>7}  {verdict}")
    print(f"\nHors historique : ~{total} tokens en {len(table)} fichier(s) mesuré(s).")
    if depassements:
        print(f"{depassements} fichier(s) au-dessus de leur limite.")
        return 1
    print("Tout est dans les limites.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
