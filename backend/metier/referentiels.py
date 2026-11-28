"""Un élément de référentiel archivé ne sert plus dans une nouvelle opération (T44)."""

from .erreurs import RefusMetier


def controler_utilisable(archive: bool, libelle: str) -> None:
    """Refuse un site, un article ou un client archivé ; `libelle` le nomme pour l'utilisateur."""
    if archive:
        raise RefusMetier(
            f"« {libelle} » est archivé : il ne sert plus dans une nouvelle opération.",
            libelle=libelle,
        )


def controler_archivable(
    libelle: str, solde_non_nul: bool, en_transit: bool, transit_sortant: bool = False
) -> None:
    """Refuse d'archiver un site ou un article qui a du stock ou du transit (B3, H44).

    Un article archivé ne sert plus : un transit vers lui ne se fermerait plus.
    Le reste à livrer s'ajoutera avec les commandes (M-6, M-7).
    """
    if solde_non_nul:
        raise RefusMetier(
            f"« {libelle} » a encore du stock : on ne l'archive pas.",
            libelle=libelle,
        )
    if en_transit:
        raise RefusMetier(
            f"« {libelle} » a de la marchandise en transit : on ne l'archive pas.",
            libelle=libelle,
        )
    # M-10 (T54, T97) : un site d'origine qui a un envoi non reçu ne s'archive pas.
    if transit_sortant:
        raise RefusMetier(
            f"« {libelle} » a envoyé de la marchandise qui n'est pas encore reçue : "
            "on ne l'archive pas.",
            libelle=libelle,
        )


def controler_client_archivable(libelle: str, commande_non_soldee: bool) -> None:
    """Refuse d'archiver un client qui a une commande non soldée (B3, H44, T83)."""
    if commande_non_soldee:
        raise RefusMetier(
            f"« {libelle} » a une commande non soldée : on ne l'archive pas.",
            libelle=libelle,
        )


def controler_article_sans_reste(libelle: str, reste_a_livrer: bool) -> None:
    """Refuse d'archiver un article qui a un reste à livrer sur une commande (B3, H44, M-7)."""
    if reste_a_livrer:
        raise RefusMetier(
            f"« {libelle} » a un reste à livrer sur une commande : on ne l'archive pas.",
            libelle=libelle,
        )


def controler_magasin_sans_commande_ouverte(libelle: str, commande_non_soldee: bool) -> None:
    """Refuse d'archiver un magasin qui a une commande non soldée (H55) : un magasin archivé
    ne livre plus et n'annule plus, la commande ne se solderait jamais."""
    if commande_non_soldee:
        raise RefusMetier(
            f"« {libelle} » a une commande non soldée : on ne l'archive pas.",
            libelle=libelle,
        )


def controler_unite_choisie(nom: str, archivee: bool) -> None:
    """Refuse de choisir une unité archivée pour un article (ADR 0017) ; un article qui la
    porte déjà la garde."""
    if archivee:
        raise RefusMetier(f"L'unité « {nom} » est archivée : elle ne se choisit plus.", libelle=nom)
