"""Outils communs des gestes de stock (M-4, puis M-5 et M-10 ; T75, T77).

Un geste suit cet ordre : `rejeu` (la clé déjà connue rend l'opération telle
quelle, avant tout contrôle, T72) ; `exiger_droit` ; `lire_lignes` ; ses propres
contrôles ; puis un seul appel à `enregistrer_operation`.
"""

from collections.abc import Callable, Iterable
from decimal import Decimal
from uuid import UUID

from metier.erreurs import RefusMetier
from referentiels.models import Article

from .services import Enregistrement, Ligne, operation_deja_enregistree


def rejeu(utilisateur, cle: object, nature: str) -> Enregistrement | None:
    """L'opération déjà enregistrée sous cette clé, ou `None` (ADR 0007, T72).

    Une clé qui n'est pas un UUID est laissée au service, qui la refuse. Un
    utilisateur inactif n'est pas relu : `has_perm` est faux pour lui, il reçoit
    le refus « pas le droit » de `exiger_droit`."""
    if not isinstance(cle, UUID) or not utilisateur.is_authenticated or not utilisateur.is_active:
        return None
    return operation_deja_enregistree(utilisateur, cle, nature)


def exiger_droit(utilisateur, droit: str, geste: str) -> None:
    """Refus lisible, pas une exception de Django : l'API choisira son code (T77)."""
    if not utilisateur.has_perm(droit):
        raise RefusMetier(f"Vous n'avez pas le droit {geste}.", droit=droit)


def lire_lignes(
    lignes: Iterable[tuple[object, object]],
    lire: Callable[[object], Decimal],
    aucune: str,
    site: object = None,
) -> list[Ligne]:
    """Lit les paires (id de l'article, quantité saisie) en lignes du service.

    Toutes les lignes fautives sont réunies dans un seul `RefusMetier`, sous la
    forme des refus du service (`details["lignes"]`, rangs à partir de 1, T74) :
    paire mal formée, article inconnu, article en double (B8), quantité refusée
    par `lire`. Une quantité nulle est refusée : un geste qui l'accepte (M-5) lit
    ses lignes lui-même ou filtre avant.
    """
    paires = list(lignes)
    if not paires:
        raise RefusMetier(aucune)
    site_id = getattr(site, "pk", site)

    ids = set()
    for paire in paires:
        if isinstance(paire, tuple | list) and len(paire) == 2 and _est_id(paire[0]):
            ids.add(paire[0])
    articles = Article.objects.in_bulk(ids)

    refus: list[dict] = []
    lues: list[Ligne] = []
    vus: set[int] = set()
    for rang, paire in enumerate(paires, start=1):
        if not isinstance(paire, tuple | list) or len(paire) != 2:
            refus.append(_refus(rang, None, site_id, "Une ligne porte un article et une quantité."))
            continue
        article_id, quantite = paire
        article = articles.get(article_id) if _est_id(article_id) else None
        if article is None:
            refus.append(_refus(rang, None, site_id, "Article inconnu."))
            continue
        if article.pk in vus:
            message = f"{article} : un article ne figure qu'une fois par opération (B8)."
            refus.append(_refus(rang, article, site_id, message))
            continue
        vus.add(article.pk)
        try:
            lues.append(Ligne(article=article.pk, quantite=lire(quantite)))
        except RefusMetier as erreur:
            refus.append(_refus(rang, article, site_id, f"{article} : {erreur.message}"))

    if refus:
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)
    return lues


def _est_id(valeur: object) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def _refus(rang: int, article: Article | None, site_id: object, message: str) -> dict:
    """Mêmes clés que les refus de ligne du service (`_refus_de_ligne`, T74)."""
    return {
        "rang": rang,
        "article_id": article.pk if article else None,
        "code": article.code if article else None,
        "nom": article.nom if article else None,
        "site_id": site_id,
        "en_transit": False,
        "message": message,
        "disponible": None,
        "manque": None,
        "present_suffit": None,
    }
