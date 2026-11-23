"""Compare chaque solde à la somme de ses mouvements hors transit (ADR 0004, T55).

Les deux sens sont lus : un solde sans mouvement qui le justifie, et des
mouvements sans solde. Un solde à zéro sans mouvement n'est pas un écart (le
service de M-3 crée les soldes manquants à zéro avant de les verrouiller).
Le transit est contrôlé aussi (M-10, T96) : transit négatif d'un (site,
article), envoi reçu dont le transit ne s'annule pas, transit posé ailleurs que
sur la destination de son envoi, mouvement en transit hors envoi ou réception,
envoi dont la somme des mouvements n'est pas nulle, Transfert ou Reception liés
à une opération d'une autre nature.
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


# Chaque requête rend des lignes (site, article, quantité, envoi) ; le libellé dit l'écart.
ECARTS_DE_TRANSIT = {
    "transit négatif": """
        SELECT site.code, article.code, SUM(m.quantite), NULL
        FROM stock_mouvement m
        JOIN referentiels_site site ON site.id = m.site_id
        JOIN referentiels_article article ON article.id = m.article_id
        WHERE m.en_transit
        GROUP BY site.code, article.code
        HAVING SUM(m.quantite) < 0
    """,
    "envoi reçu dont le transit ne s'annule pas": """
        SELECT site.code, article.code, SUM(m.quantite), r.transfert_id
        FROM stock_reception r
        JOIN stock_mouvement m ON m.en_transit
            AND m.operation_id IN (r.transfert_id, r.operation_id)
        JOIN referentiels_site site ON site.id = m.site_id
        JOIN referentiels_article article ON article.id = m.article_id
        GROUP BY site.code, article.code, r.transfert_id
        HAVING SUM(m.quantite) <> 0
    """,
    "transit hors de la destination de son envoi": """
        SELECT site.code, article.code, m.quantite, t.operation_id
        FROM stock_mouvement m
        LEFT JOIN stock_reception r ON r.operation_id = m.operation_id
        JOIN stock_transfert t ON t.operation_id = COALESCE(r.transfert_id, m.operation_id)
        JOIN referentiels_site site ON site.id = m.site_id
        JOIN referentiels_article article ON article.id = m.article_id
        WHERE m.en_transit AND m.site_id <> t.site_destination_id
    """,
    "mouvement en transit hors envoi ou réception": """
        SELECT site.code, article.code, m.quantite, NULL
        FROM stock_mouvement m
        JOIN referentiels_site site ON site.id = m.site_id
        JOIN referentiels_article article ON article.id = m.article_id
        WHERE m.en_transit
          AND NOT EXISTS (SELECT 1 FROM stock_transfert t WHERE t.operation_id = m.operation_id)
          AND NOT EXISTS (SELECT 1 FROM stock_reception r WHERE r.operation_id = m.operation_id)
    """,
    "envoi dont la somme des mouvements n'est pas nulle": """
        SELECT site.code, article.code, SUM(m.quantite), t.operation_id
        FROM stock_transfert t
        JOIN stock_operation o ON o.id = t.operation_id
        JOIN stock_mouvement m ON m.operation_id = t.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        JOIN referentiels_article article ON article.id = m.article_id
        GROUP BY site.code, article.code, t.operation_id
        HAVING SUM(m.quantite) <> 0
    """,
    "Transfert ou Reception lié à une opération d'une autre nature": """
        SELECT site.code, NULL, NULL, t.operation_id
        FROM stock_transfert t
        JOIN stock_operation o ON o.id = t.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature <> 'envoi'
        UNION ALL
        SELECT site.code, NULL, NULL, r.transfert_id
        FROM stock_reception r
        JOIN stock_operation o ON o.id = r.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature <> 'reception'
    """,
}


def ecarts_de_transit() -> list[tuple[str, str, str, object, object]]:
    """(écart, site, article, quantité, envoi) pour chaque écart de transit."""
    ecarts = []
    with connection.cursor() as curseur:
        for libelle, requete in ECARTS_DE_TRANSIT.items():
            curseur.execute(requete + " ORDER BY 1, 2")
            ecarts += [(libelle, *ligne) for ligne in curseur.fetchall()]
    return ecarts


def ecarts_de_solde() -> list[tuple[str, str, object, object]]:
    """(site, article, solde, somme des mouvements) pour chaque écart."""
    with connection.cursor() as curseur:
        curseur.execute(ECARTS)
        return curseur.fetchall()


class Command(BaseCommand):
    help = "Compare chaque solde à la somme de ses mouvements hors transit ; contrôle le transit."

    def handle(self, *args, **options) -> None:
        ecarts = ecarts_de_solde()
        for site, article, solde, somme in ecarts:
            self.stdout.write(
                f"Écart : site {site}, article {article} : solde {solde}, mouvements {somme}"
            )
        transit = ecarts_de_transit()
        for libelle, site, article, quantite, envoi in transit:
            de_l_envoi = f" (envoi n° {envoi})" if envoi is not None else ""
            ligne = f", article {article}, quantité {quantite}" if article is not None else ""
            self.stdout.write(f"Écart de transit : {libelle}{de_l_envoi} : site {site}{ligne}")
        if ecarts or transit:
            raise CommandError(
                f"{len(ecarts)} écart(s) entre les soldes et les mouvements, "
                f"{len(transit)} écart(s) de transit."
            )
        self.stdout.write("Aucun écart entre les soldes et les mouvements, ni dans le transit.")
