"""Colonnes d'admin dites en mots (ADR 0021).

Django dessine un champ oui/non par une coche verte ou une croix rouge, avec
le texte de remplacement « True » ou « False » : l'état n'y est dit par aucun
mot français. Ces colonnes disent « Oui » ou « Non », en texte.
"""

from django.contrib import admin


def colonne_oui_non(champ: str, libelle: str):
    """Colonne ou champ en lecture seule qui dit « Oui » ou « Non » pour un champ booléen."""

    @admin.display(description=libelle, ordering=champ)
    def colonne(self, objet) -> str:
        return "Oui" if getattr(objet, champ) else "Non"

    return colonne
