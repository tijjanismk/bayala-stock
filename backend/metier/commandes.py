"""Règles d'une commande : reste à livrer d'une ligne, reprise pour erreur comprise
(ADR 0008, H42, T44), et saisie (magasin, lignes par article et site ; H2, H36, H51,
ADR 0022).

Reste à livrer = commandé − livré + repris pour erreur − annulé.
Un retour de cause « client » ne change pas le reste ; les retours des deux
causes confondues ne dépassent pas le livré.
Toutes les quantités sont des `Decimal` déjà lus par le serveur ; un flottant,
un zéro ou un négatif là où un geste porte une quantité est refusé.
"""

from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import afficher_quantite, exiger_cumul, exiger_positive


def reste_a_livrer(
    *, commande: Decimal, livre: Decimal, repris_pour_erreur: Decimal, annule: Decimal
) -> Decimal:
    """Le reste à livrer d'une ligne ; refuse des cumuls incohérents."""
    commande = exiger_cumul(commande, "commandé")
    livre = exiger_cumul(livre, "livré")
    repris_pour_erreur = exiger_cumul(repris_pour_erreur, "repris pour erreur")
    annule = exiger_cumul(annule, "annulé")
    if repris_pour_erreur > livre:
        raise RefusMetier("Le repris pour erreur ne dépasse pas le livré.")
    reste = commande - livre + repris_pour_erreur - annule
    if reste < 0:
        raise RefusMetier("Le livré et l'annulé dépassent le commandé.", reste=reste)
    return reste


def controler_livraison(reste: Decimal, quantite: Decimal) -> None:
    """Une livraison ne dépasse pas le reste à livrer de sa ligne."""
    reste = exiger_cumul(reste, "reste à livrer")
    quantite = exiger_positive(quantite, "quantité livrée")
    if quantite > reste:
        raise RefusMetier(
            f"La livraison dépasse le reste à livrer ({afficher_quantite(reste)}).",
            reste=reste,
        )


def controler_annulation(reste: Decimal, quantite: Decimal) -> None:
    """Une annulation du non-livré ne dépasse pas le reste à livrer de sa ligne (H5)."""
    reste = exiger_cumul(reste, "reste à livrer")
    quantite = exiger_positive(quantite, "quantité annulée")
    if quantite > reste:
        raise RefusMetier(
            f"L'annulation dépasse le reste à livrer ({afficher_quantite(reste)}).",
            reste=reste,
        )


# Annulation du non-livré (M-8) : cause codée (B11, H43).

CAUSES_ANNULATION = ("rupture", "client", "erreur")


def controler_cause_annulation(cause: object) -> str:
    """Une annulation porte une cause connue : rupture, client (il renonce) ou erreur
    (H43) ; le rapport des ruptures ne compte que « rupture ». La base le refuse aussi."""
    if not isinstance(cause, str) or cause not in CAUSES_ANNULATION:
        raise RefusMetier(
            "Une annulation porte une cause : rupture, client ou erreur (H43).",
            causes=list(CAUSES_ANNULATION),
        )
    return cause


# Retour (M-9) : cause codée (B12, H42), magasin qui a livré (H32).

CAUSES_RETOUR = ("client", "erreur_saisie")


def controler_cause_retour(cause: object) -> str:
    """Un retour porte une cause connue : client (il rend la marchandise ; le reste à
    livrer ne change pas) ou erreur_saisie (reprise pour erreur : le reste est rouvert,
    H42). La base le refuse aussi (B12)."""
    if not isinstance(cause, str) or cause not in CAUSES_RETOUR:
        raise RefusMetier(
            "Un retour porte une cause : client ou erreur_saisie (B12, H42).",
            causes=list(CAUSES_RETOUR),
        )
    return cause


def controler_site_du_retour(site_id: object, site_livraison_id: int, libelle: str) -> None:
    """Un retour rentre dans le stock du magasin qui a fait la livraison (H32) ; un autre
    magasin renvoie le client, ou la marchandise suit un transfert."""
    if site_id != site_livraison_id:
        raise RefusMetier(
            f"Seul le magasin qui a fait la livraison, « {libelle} », reçoit son retour (H32).",
            magasin_id=site_livraison_id,
        )


def controler_client_pour_reprise(client_archive: bool, libelle: str) -> None:
    """Une reprise pour erreur rouvre la commande : refusée pour un client archivé, qui
    aurait sinon une commande non soldée (B3, H57)."""
    if client_archive:
        raise RefusMetier(
            f"Le client « {libelle} » est archivé : une reprise pour erreur rouvrirait sa "
            "commande ; désarchivez-le d'abord (H57).",
        )


def controler_retour(livre: Decimal, deja_retourne: Decimal, quantite: Decimal) -> None:
    """Les retours d'une ligne livrée, causes « client » et « erreur de saisie » confondues,
    ne dépassent pas le livré."""
    livre = exiger_cumul(livre, "livré")
    deja_retourne = exiger_cumul(deja_retourne, "déjà retourné")
    quantite = exiger_positive(quantite, "quantité retournée")
    if deja_retourne > livre:
        raise RefusMetier("Le déjà retourné dépasse le livré : cumuls incohérents.")
    retournable = livre - deja_retourne
    if quantite > retournable:
        raise RefusMetier(
            f"Le retour dépasse ce qui reste à rendre ({afficher_quantite(retournable)}).",
            retournable=retournable,
        )


# Saisie d'une commande (M-6) : magasin, articles, quantités (H2, H36, H51).


def controler_magasin(est_magasin: bool, libelle: str) -> None:
    """Seul un magasin reçoit une commande ; un dépôt ne livre pas (H2)."""
    if not est_magasin:
        raise RefusMetier(
            f"« {libelle} » est un entrepôt : seul un magasin reçoit une commande (H2).",
            libelle=libelle,
        )


def controler_au_moins_une_ligne(nombre_de_lignes: int) -> None:
    """Une commande porte au moins une ligne (H51)."""
    if nombre_de_lignes < 1:
        raise RefusMetier("Une commande porte au moins une ligne.")


def controler_ligne_une_fois(article: object, site: object, deja_vues: set) -> None:
    """Une commande ne porte pas deux fois le même article au même site (H36, remplacée
    par l'ADR 0022) : on augmente la quantité de la ligne ; un article sorti de deux sites
    fait deux lignes."""
    if (article, site) in deja_vues:
        raise RefusMetier(
            "Un article ne figure qu'une fois par site dans une commande : "
            "augmentez la quantité de sa ligne (H36, ADR 0022).",
            article=article,
            site=site,
        )


def controler_site_de_ligne(
    site_id: object, rattachement_id: int | None, magasin_id: int, libelle_magasin: str
) -> None:
    """Le site d'une ligne est le magasin de la commande ou l'un de ses dépôts (ADR 0022,
    schéma, table 12). `rattachement_id` : le magasin de rattachement du site, `None` pour
    un magasin ou un site inconnu. Un id mal formé n'est jamais égal."""
    if not isinstance(site_id, int) or isinstance(site_id, bool):
        site_id = None
    if site_id is None or (site_id != magasin_id and rattachement_id != magasin_id):
        raise RefusMetier(
            f"Une ligne se prend au magasin de la commande, « {libelle_magasin} », "
            "ou dans l'un de ses entrepôts (ADR 0022).",
            magasin_id=magasin_id,
        )


def designer_ligne(sites_de_l_article: list[int], site: object) -> int:
    """Le site de la ligne que désigne (article, site) parmi les lignes de cet article
    dans la commande. Sans site : la ligne unique de l'article ; si l'article est sur
    plusieurs lignes, le site est exigé (jamais deviné)."""
    if not sites_de_l_article:
        raise RefusMetier("cet article n'est pas dans la commande.")
    if site is None:
        if len(sites_de_l_article) > 1:
            raise RefusMetier(
                "cet article est sur plusieurs lignes de la commande : indiquez le site (ADR 0022)."
            )
        return sites_de_l_article[0]
    if site not in sites_de_l_article:
        raise RefusMetier("cet article n'est pas dans la commande à ce site.", site_id=site)
    return site


def designer_ligne_a_livrer(sites_de_l_article: list[int], site_livraison: object) -> int:
    """Le site de la ligne qu'une livraison depuis `site_livraison` sert : la ligne de cet
    article à ce site si elle existe (livraison depuis son site, pour tous) ; sinon la ligne
    unique de l'article, livrée d'un autre site (superutilisateur, motif : `exiger_motif`) ;
    sinon refus : plusieurs lignes, aucune à ce site, le site de la ligne est ambigu."""
    if not sites_de_l_article:
        raise RefusMetier("cet article n'est pas dans la commande.")
    if site_livraison in sites_de_l_article:
        return site_livraison
    if len(sites_de_l_article) > 1:
        raise RefusMetier(
            "cet article est sur plusieurs lignes de la commande, aucune à ce site : "
            "livrez chaque ligne depuis son site (ADR 0022)."
        )
    return sites_de_l_article[0]


def lire_motif_de_livraison(valeur: object) -> str | None:
    """Le motif d'une livraison : bords retirés, vide ou absent → `None` ; un texte seul."""
    if valeur is None:
        return None
    if not isinstance(valeur, str):
        raise RefusMetier("Le motif est un texte.")
    return valeur.strip() or None


def exiger_motif_hors_site(superutilisateur_actif: bool, motif: str | None) -> None:
    """Livrer une ligne depuis un autre site que le sien : le superutilisateur actif seul
    (`details["droit"]` : 403), avec un motif (422) ; la commande ne change pas (ADR 0022)."""
    if not superutilisateur_actif:
        raise RefusMetier(
            "Une ligne se livre depuis son site : un autre site du magasin ou de ses entrepôts "
            "est réservé au superutilisateur (ADR 0022).",
            droit="superutilisateur",
        )
    if not motif:
        raise RefusMetier(
            "Livrer une ligne depuis un autre site que le sien porte un motif (ADR 0022)."
        )


def controler_retrait_de_ligne(nombre_de_lignes: int) -> None:
    """La dernière ligne ne se retire pas (H51) : une commande saisie par erreur se solde
    par l'annulation du non-livré."""
    if nombre_de_lignes <= 1:
        raise RefusMetier(
            "La dernière ligne d'une commande ne se retire pas : "
            "annulez le non-livré pour solder la commande (H51)."
        )


# Livraison (M-7, M-15, M-21) : le magasin de la commande livre, depuis son propre stock et
# celui de ses dépôts, jamais d'un autre magasin (H2 révisée, ADR 0015) ; une ligne se
# livre depuis son site (ADR 0022).


def controler_site_de_livraison(
    site_id: object, rattachement_id: int | None, magasin_id: int, libelle_magasin: str
) -> None:
    """Le site qui livre est le magasin de la commande ou l'un de ses dépôts (ADR 0015,
    schéma, table 13). `rattachement_id` : le magasin de rattachement du site, `None`
    pour un magasin ou un site inconnu. Un id mal formé n'est jamais égal (T102)."""
    if not isinstance(site_id, int) or isinstance(site_id, bool):
        site_id = None
    if site_id is None or (site_id != magasin_id and rattachement_id != magasin_id):
        raise RefusMetier(
            f"Seuls le magasin de la commande, « {libelle_magasin} », et ses entrepôts "
            "la livrent (ADR 0015).",
            magasin_id=magasin_id,
        )


def controler_sites_du_geste(site_ids: list[object]) -> None:
    """Un geste de livraison touche au moins un site, chacun une seule fois (ADR 0015) :
    une `Livraison` par site touché."""
    if not site_ids:
        raise RefusMetier("Une livraison porte au moins un article.")
    if len(set(site_ids)) != len(site_ids):
        raise RefusMetier("Un site ne figure qu'une fois dans un geste de livraison.")


# Référence de la commande (M-17, ADR 0019) : ce que dit la pièce de l'autre logiciel.

LONGUEUR_REFERENCE = 50


def lire_reference(valeur: object) -> str | None:
    """La référence saisie : bords retirés, vide (ou absente) → `None` ; jamais `''`.

    Libre et non unique (ADR 0019) ; plus de 50 caractères, ou autre chose que du
    texte, est refusé.
    """
    if valeur is None:
        return None
    if not isinstance(valeur, str):
        message = "La référence est un texte."
        raise RefusMetier(message, champs={"reference": message})
    texte = valeur.strip()
    if len(texte) > LONGUEUR_REFERENCE:
        message = (
            f"La référence tient en {LONGUEUR_REFERENCE} caractères au plus (ici {len(texte)})."
        )
        raise RefusMetier(message, champs={"reference": message}, longueur=len(texte))
    return texte or None
