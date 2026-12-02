"""Référentiels : un élément archivé ne sert plus (T44) ; le magasin, ses entrepôts et son
stock propre (ADR 0023)."""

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


# Magasin, ses entrepôts et son stock propre (ADR 0023, M-22). Le code dit `depot`, les
# messages disent « entrepôt » (ADR 0023, D2).


def controler_stock_propre(libelle: str, nature: str, vend_son_stock: bool | None) -> None:
    """Refuse d'écrire du stock sur un magasin qui ne vend pas son propre stock : il ne
    reçoit ni ne sort de marchandise, tout passe par ses entrepôts (ADR 0023, A1). Un
    entrepôt, ou un magasin à « oui », passe."""
    if nature == "magasin" and vend_son_stock is False:
        raise RefusMetier(
            f"« {libelle} » ne vend pas son propre stock : il ne reçoit ni ne sort de "
            "marchandise ; passez par l'un de ses entrepôts.",
            libelle=libelle,
        )


def controler_site_de_vente(libelle: str, nature: str, vend_son_stock: bool | None) -> None:
    """Une ligne de commande ne porte pas un magasin qui ne vend pas son propre stock
    (ADR 0023) ; elle se prend dans l'un de ses entrepôts."""
    if nature == "magasin" and vend_son_stock is False:
        raise RefusMetier(
            f"« {libelle} » ne vend pas son propre stock : une ligne se prend dans l'un "
            "de ses entrepôts.",
            libelle=libelle,
        )


def site_par_defaut(
    magasin_id: int, vend_son_stock: bool | None, depots_non_archives: list[int]
) -> int:
    """Le site d'une ligne envoyée sans site (T640, ADR 0023) : le magasin s'il vend son
    stock ; sinon son seul entrepôt non archivé ; sinon le site est exigé, jamais deviné."""
    if vend_son_stock is not False:
        return magasin_id
    if len(depots_non_archives) == 1:
        return depots_non_archives[0]
    raise RefusMetier("Indiquez l'entrepôt de cette ligne.", magasin_id=magasin_id)


def controler_dernier_depot(libelle_magasin: str, autres_depots_non_archives: int) -> None:
    """Un magasin garde toujours un entrepôt non archivé (ADR 0023, B1) : le dernier ne
    s'archive pas et ne change pas de magasin."""
    if autres_depots_non_archives == 0:
        raise RefusMetier(
            f"« {libelle_magasin} » garde toujours un entrepôt : on n'archive pas son "
            "dernier entrepôt, on n'en change pas le magasin.",
            libelle=libelle_magasin,
        )


def controler_droit_de_reglage(superutilisateur: bool) -> None:
    """Changer `vend_son_stock` d'un magasin : le superutilisateur actif seul (ADR 0023, C1)."""
    if not superutilisateur:
        raise RefusMetier(
            "Seul le superutilisateur change ce que vend un magasin (ADR 0023).",
            droit="superutilisateur",
        )


def controler_passage_a_non(
    libelle: str, *, stock_non_nul: bool, ligne_ouverte: bool, depots_non_archives: int
) -> None:
    """Passer un magasin à « ne vend pas son propre stock » (ADR 0023, C1) exige un stock
    nul au magasin (transit compris, T801), aucune ligne de commande ouverte sur lui, et un
    entrepôt non archivé pour servir ses commandes (T802). Passer à « oui » est libre."""
    if stock_non_nul:
        raise RefusMetier(
            f"« {libelle} » a encore du stock : videz-le vers ses entrepôts avant de dire "
            "qu'il ne vend pas son propre stock.",
            libelle=libelle,
        )
    if ligne_ouverte:
        raise RefusMetier(
            f"« {libelle} » porte des lignes de commande encore ouvertes : livrez-les, "
            "annulez-les ou passez-les à un entrepôt d'abord.",
            libelle=libelle,
        )
    if depots_non_archives == 0:
        raise RefusMetier(
            f"« {libelle} » n'a aucun entrepôt : créez-en un avant de dire qu'il ne vend "
            "pas son propre stock.",
            libelle=libelle,
        )
