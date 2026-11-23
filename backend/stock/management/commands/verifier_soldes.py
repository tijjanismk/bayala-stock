"""Compare chaque solde à la somme de ses mouvements hors transit (ADR 0004, T55).

Les deux sens sont lus : un solde sans mouvement qui le justifie, et des
mouvements sans solde. Un solde à zéro sans mouvement n'est pas un écart (le
service de M-3 crée les soldes manquants à zéro avant de les verrouiller).
Un écart fait échouer la commande (code de sortie non nul) : la tâche de nuit
(D-4) et les tests le voient.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

ECARTS = """
WITH mouvements AS (
    SELECT site_id, article_id, SUM(quantite) AS quantite
    FROM stock_mouvement
    WHERE NOT en_transit
    GROUP BY site_id, article_id
)
SELECT site.code, article.code, COALESCE(s.quantite, 0), COALESCE(m.quantite, 0)
FROM stock_solde s
FULL JOIN mouvements m ON m.site_id = s.site_id AND m.article_id = s.article_id
JOIN referentiels_site site ON site.id = COALESCE(s.site_id, m.site_id)
JOIN referentiels_article article ON article.id = COALESCE(s.article_id, m.article_id)
WHERE COALESCE(s.quantite, 0) <> COALESCE(m.quantite, 0)
ORDER BY site.code, article.code
"""


def ecarts_de_solde() -> list[tuple[str, str, object, object]]:
    """(site, article, solde, somme des mouvements) pour chaque écart."""
    with connection.cursor() as curseur:
        curseur.execute(ECARTS)
        return curseur.fetchall()


class Command(BaseCommand):
    help = "Compare chaque solde à la somme de ses mouvements hors transit."

    def handle(self, *args, **options) -> None:
        ecarts = ecarts_de_solde()
        for site, article, solde, somme in ecarts:
            self.stdout.write(
                f"Écart : site {site}, article {article} : solde {solde}, mouvements {somme}"
            )
        if ecarts:
            raise CommandError(f"{len(ecarts)} écart(s) entre les soldes et les mouvements.")
        self.stdout.write("Aucun écart entre les soldes et les mouvements.")
