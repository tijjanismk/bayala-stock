"""Documents PDF fabriqués par le serveur (ADR 0028 ; A-33, puis A-34 et A-35).

Module commun, sans modèle :
- `pdf.py` : le socle. Feuille A4 ou A5, police embarquée (Noto Sans, lettres du bambara),
  en-tête répété sur chaque page (bloc de la société de l'ADR 0029 s'il est donné, titre,
  numéro, détails), pied « Page x sur y » ;
- `ecriture.py` : quantités et dates écrites en français, comme à l'écran ; aucune règle ;
- `bons.py` : le bon d'une opération, construit depuis le détail que lit l'écran.

Un document ne calcule rien (règle 5) : il met en page ce que la requête de l'écran rend.
Polices : `polices/`, Noto Sans 2.015 en TrueType, licence SIL OFL 1.1 (`polices/OFL.txt`).
"""
