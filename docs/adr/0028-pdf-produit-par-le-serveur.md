# ADR 0028 — Les documents PDF sont produits par le serveur, avec ReportLab

Statut : proposé le 2026-12-05, accepté le 2026-12-05

Complète l'ADR 0001 sur un point (« Impression : la feuille de style d'impression du
navigateur, sans outil PDF en V1 ») ; l'ADR 0001 n'est pas réécrit.

## Contexte

Le 2026-12-05, le porteur demande « l'impression des différentes opérations et les rapports
en A4, A5 et PDF » et tranche quatre points :

- le PDF est **un fichier fabriqué par le serveur**, pas l'« Enregistrer en PDF » du navigateur ;
- les documents : les rapports (triés ou regroupés comme à l'écran), la fiche d'une commande,
  d'un déplacement, d'un inventaire, et **un bon de livraison** ; le cadrage le mettait hors
  périmètre (« sans bon imprimé », « demandé ainsi ») : le porteur revient sur cette ligne ;
- A4 ou A5 **se choisit au moment d'imprimer** ;
- une opération imprimée est **un bon mis en forme** : en-tête, numéro, date, lignes, signatures.

Aujourd'hui : un bouton « Imprimer » (`BoutonImprimer`, `globalThis.print()`) sur le stock, la
fiche des mouvements, la page d'une opération et les rapports ; une feuille `@page { size: A4 }`
commune ; aucune dépendance PDF ; les exports Excel viennent du serveur (openpyxl), par la même
requête que l'écran, tri et regroupement compris (`rapports/export.py`, `rapports/tri.py`).

Contraintes du terrain :

- machine du porteur sous Windows 11, **sans Docker** ; `scripts/verifier.ps1` doit y tourner
  sans rien installer hors de `uv sync` ;
- production : un serveur Linux (déploiement pas encore décidé, D-1) ; Python 3.14 ;
- les postes des sites n'ont qu'un navigateur ; l'imprimante est celle du poste ;
- noms de clients et d'articles en français, peut-être avec des lettres du bambara (ɛ, ɔ, ɲ, ŋ) :
  les polices de base d'un PDF ne les ont pas, il faut une police embarquée ;
- un rapport peut compter des milliers de lignes (plafond de l'Excel : 50 000).

## Options

| | A. ReportLab | B. fpdf2 | C. WeasyPrint |
|---|---|---|---|
| Principe | on compose le document en Python (tableaux, en-têtes, pieds de page) | on dessine en Python, page par page, avec une aide pour les tableaux | on écrit du HTML et du CSS, la bibliothèque les met en page |
| Coût d'apprentissage | moyen : Platypus (flux, gabarits de page) | faible | faible pour le HTML, mais le CSS d'impression a ses pièges |
| Coût d'exploitation | `uv sync` suffit, sous Windows comme sous Linux (Python pur, plus Pillow) | `uv sync` suffit (Python pur, plus Pillow et fonttools) | demande Pango **installé sur le système** : paquet sous Linux, MSYS2 ou GTK à la main sous Windows |
| Maturité et support | depuis 2000, société éditrice, 5.x en 2026 ; pas de date de fin de support publiée | active, communauté ; pas de date de fin de support publiée | active ; pas de date de fin de support publiée |
| Licence | BSD | LGPL 3.0 | BSD |
| Facilité pour un agent de code | très documentée, beaucoup d'exemples | bien documentée, API plus récente pour les tableaux | la plus simple à écrire, la plus dure à déboguer sans voir la page |
| Plus gros risque | lenteur sur un tableau de plusieurs milliers de lignes | tableaux longs et « page x sur y » moins éprouvés | la vérification casse sur le poste du porteur tant que Pango n'y est pas |

Écartées sans tableau : un navigateur sans écran sur le serveur (Chromium, Playwright), qui
reprendrait la feuille d'impression mais installe un navigateur en production ; xhtml2pdf, qui
ajoute six paquets, dont ReportLab, pour un CSS limité ; LaTeX, une installation système de plus.

## Décision

Le serveur fabrique les PDF avec **ReportLab**, en A4 ou en A5, par la même requête que l'écran.

| Brique | Version retenue | Sortie | Fin de support | Relais |
|---|---|---|---|---|
| reportlab | 5.0.1 (`>=5.0.1,<5.1`) | 2026-08-20 | non publiée | 5.1 après le démarrage (5.1.3 date du 2026-12-01 : trop récente) |
| pillow (exigé par reportlab) | 13.0.0 (`uv.lock`) | 2026-10-16 | non publiée ; une version par trimestre | la suivante, à chaque trimestre |
| charset-normalizer (exigé par reportlab) | 3.5.3 (`uv.lock`) | 2026-11-23 | non publiée | — |
| Python | 3.14 (déjà là) | — | 2030-10-31 | — |

Vérifié le 2026-12-05 sur `pypi.org/pypi/<paquet>/json` et `endoflife.date/api/python.json` :
versions, dates, dépendances, Python 3.14 déclaré par reportlab 5.0.1, roue `cp314` de Pillow.
Non vérifié : les notes de version de reportlab 5.1.1 à 5.1.3 ; aucun des trois outils n'est
suivi par endoflife.date (réponse 404) ; rien n'a encore été installé ni essayé ici.

## Justification

1. Le terrain : `uv sync` doit suffire sur le Windows du porteur. WeasyPrint demande Pango
   sur le système : la vérification ne tournerait plus sans une installation à la main.
2. Le besoin : des tableaux longs, l'en-tête répété, « page x sur y », des signatures en pied.
   C'est le métier de Platypus ; fpdf2 le fait, avec moins de recul.
3. La maturité : vingt-cinq ans, une société derrière, licence BSD.
4. Une seule mise en page par document : le bon n'existe que côté serveur ; l'écran n'en
   refait pas une copie en CSS.
5. La règle 5 tient : le PDF montre ce que la requête rend, il ne calcule rien.

## Conséquences

Positives : un vrai fichier, le même sur tous les postes ; A4 et A5 par un paramètre ; le tri
et le regroupement de l'écran suivis, comme pour l'Excel ; rien à installer hors de `uv sync`.

Négatives : trois paquets de plus à tenir à jour (Pillow reçoit des correctifs de sécurité) ;
une mise en page écrite en Python, que l'on ne voit qu'en ouvrant le PDF ; une police libre à
embarquer dans le dépôt (à choisir dans la tâche) ; un plafond de lignes propre au PDF à
décider ; l'impression du navigateur et le PDF vivront côte à côte sur les rapports tant qu'on
ne retire pas la première ; le cadrage est à corriger par une ligne datée (bon de livraison).

## Contre-argument conservé

WeasyPrint laisserait écrire le bon en HTML et en CSS, avec les couleurs et les mots de
l'application, et `@page { size: A5 }` suffirait. Il n'a pas gagné parce que Pango ne s'installe
pas par `uv sync` sous Windows, et que le projet n'a pas Docker pour le cacher.

## Conditions de reconsidération

- Un rapport courant met plus de dix secondes à sortir en PDF sur le serveur réel (D-5).
- Le porteur veut des documents à la charte (logo, couleurs, mise en page riche) que Platypus
  rend pénibles à tenir.
- Docker entre en production et en développement (D-1) : Pango ne coûte plus rien.
- ReportLab cesse de publier pour la version de Python du projet.
