"""Le reste à livrer par article, pour les tests où chaque article n'a qu'une ligne.

`commandes.services.restes_a_livrer` rend le reste de chaque ligne, par id de ligne (ADR
0022) ; un article sorti de deux sites y a deux entrées, que ce relevé somme."""

from decimal import Decimal

from commandes.models import LigneCommande
from commandes.services import restes_a_livrer


def restes_par_article(commande) -> dict[int, Decimal]:
    articles = dict(
        LigneCommande.objects.filter(commande_id=getattr(commande, "pk", commande)).values_list(
            "pk", "article_id"
        )
    )
    somme: dict[int, Decimal] = {}
    for ligne_id, reste in restes_a_livrer(commande).items():
        article_id = articles[ligne_id]
        somme[article_id] = somme.get(article_id, Decimal(0)) + reste
    return somme
