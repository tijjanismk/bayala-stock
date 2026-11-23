"""Un élément de référentiel archivé ne sert plus dans une nouvelle opération (T44)."""

from .erreurs import RefusMetier


def controler_utilisable(archive: bool, libelle: str) -> None:
    """Refuse un site, un article ou un client archivé ; `libelle` le nomme pour l'utilisateur."""
    if archive:
        raise RefusMetier(
            f"« {libelle} » est archivé : il ne sert plus dans une nouvelle opération.",
            libelle=libelle,
        )
