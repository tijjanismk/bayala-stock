"""Compare chaque solde à la somme de ses mouvements hors transit (ADR 0004, T55).

Les deux sens sont lus : un solde sans mouvement qui le justifie, et des
mouvements sans solde. Un solde à zéro sans mouvement n'est pas un écart (le
service de M-3 crée les soldes manquants à zéro avant de les verrouiller).
Un solde négatif n'est pas un écart non plus (ADR 0027, M-25) : il est compté, et la
dernière ligne dit combien il y en a, pour que la tâche de nuit (D-4) les montre.
Le transit est contrôlé aussi (M-10, T96) : transit négatif d'un (site,
article), envoi reçu dont le transit ne s'annule pas, transit posé ailleurs que
sur la destination de son envoi, mouvement en transit hors envoi, réception ou leur
contre-passation, envoi dont la somme des mouvements n'est pas nulle, Transfert ou Reception liés
à une opération d'une autre nature.
Livraisons et annulations aussi (M-8, comme T96) : `Livraison` ou `Annulation` liée
à une opération d'une autre nature ou d'un autre site que le magasin de sa
commande, mouvement d'une annulation, opération `livraison` ou `annulation` sans
son détail. Retours aussi (M-9, T118) : `Retour` lié à une opération d'une autre
nature ou d'un autre site que celui de sa livraison, opération `retour` sans son
détail, mouvements d'un retour différents de ses lignes (par article : +quantité,
hors transit, sur le site de l'opération), retourné au-delà du livré d'une ligne de
livraison, ligne de retour d'une autre livraison que celle de son retour, retour daté
avant sa livraison. Les tables des commandes sont lues en SQL :
`stock` n'importe pas `commandes`.
Remplacements aussi (M-18, ADR 0020) : contre-passation sans document corrigé, document
corrigé sans contre-passation ou d'une autre nature que son original, contre-passation dont
les mouvements ne sont pas l'inverse de ceux de son original, ou d'une autre date ou d'un
autre site. M-20 : envoi remplacé dont la réception ne l'est pas (et l'inverse), réception
corrigée qui ne reçoit pas l'envoi corrigé, envoi ou réception corrigé sans son détail.
M-19 : retour non remplacé d'une livraison remplacée, retour corrigé hors de la livraison de son
original et de la livraison corrigée, livraison ou annulation corrigée d'une autre commande,
livré et annulé au-delà du commandé (documents vivants seulement), retourné au-delà du livré
(retours vivants seulement).
M-24 (ADR 0025) : opération `inventaire` dont les mouvements ne sont pas les écarts (compté −
lu) des lignes qui la citent, ligne d'inventaire liée à une opération d'une autre nature ou
d'un autre site que son inventaire.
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
        JOIN stock_operation o ON o.id = m.operation_id
        LEFT JOIN stock_reception r ON r.operation_id = COALESCE(o.annule_id, o.id)
        JOIN stock_transfert t ON t.operation_id = COALESCE(r.transfert_id, o.annule_id, o.id)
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
          AND NOT EXISTS (
              SELECT 1 FROM stock_operation c
              WHERE c.id = m.operation_id AND c.nature = 'contre_passation'
                AND (EXISTS (SELECT 1 FROM stock_transfert t WHERE t.operation_id = c.annule_id)
                     OR EXISTS (SELECT 1 FROM stock_reception r WHERE r.operation_id = c.annule_id))
          )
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


# Chaque requête rend des lignes (site, opération) ; le libellé dit l'écart (M-8).
ECARTS_DES_COMMANDES = {
    "Livraison ou Annulation liée à une opération d'une autre nature": """
        SELECT site.code, o.id
        FROM commandes_livraison d
        JOIN stock_operation o ON o.id = d.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature <> 'livraison'
        UNION ALL
        SELECT site.code, o.id
        FROM commandes_annulation d
        JOIN stock_operation o ON o.id = d.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature <> 'annulation'
    """,
    # Une livraison part du magasin de sa commande ou de l'un de ses dépôts (M-15, ADR
    # 0015) ; une annulation, du magasin seul (T105).
    "Livraison ou Annulation hors des sites de sa commande": """
        SELECT site.code, o.id
        FROM (SELECT operation_id, commande_id, TRUE AS livraison FROM commandes_livraison
              UNION ALL
              SELECT operation_id, commande_id, FALSE FROM commandes_annulation) d
        JOIN stock_operation o ON o.id = d.operation_id
        JOIN commandes_commande c ON c.id = d.commande_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.site_id <> c.magasin_id
          AND NOT (d.livraison AND site.magasin_id IS NOT DISTINCT FROM c.magasin_id)
    """,
    "mouvement d'une annulation": """
        SELECT DISTINCT site.code, o.id
        FROM stock_operation o
        JOIN stock_mouvement m ON m.operation_id = o.id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature = 'annulation'
    """,
    "opération livraison ou annulation sans son détail": """
        SELECT site.code, o.id
        FROM stock_operation o
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE (o.nature = 'livraison'
               AND NOT EXISTS (SELECT 1 FROM commandes_livraison d WHERE d.operation_id = o.id))
           OR (o.nature = 'annulation'
               AND NOT EXISTS (SELECT 1 FROM commandes_annulation d WHERE d.operation_id = o.id))
    """,
    # Retours (M-9, T118).
    "Retour lié à une opération d'une autre nature": """
        SELECT site.code, o.id
        FROM commandes_retour d
        JOIN stock_operation o ON o.id = d.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature <> 'retour'
    """,
    "Retour hors du site de sa livraison": """
        SELECT site.code, o.id
        FROM commandes_retour d
        JOIN stock_operation o ON o.id = d.operation_id
        JOIN stock_operation ol ON ol.id = d.livraison_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.site_id <> ol.site_id
    """,
    "opération retour sans son détail": """
        SELECT site.code, o.id
        FROM stock_operation o
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature = 'retour'
          AND NOT EXISTS (SELECT 1 FROM commandes_retour d WHERE d.operation_id = o.id)
    """,
    "mouvements d'un retour différents de ses lignes": """
        WITH mouvements AS (
            SELECT m.operation_id, m.article_id,
                   SUM(CASE WHEN m.en_transit OR m.site_id <> o.site_id OR m.quantite <= 0
                            THEN NULL ELSE m.quantite END) AS quantite,
                   COUNT(*) AS nombre
            FROM stock_mouvement m
            JOIN stock_operation o ON o.id = m.operation_id
            WHERE o.nature = 'retour'
            GROUP BY m.operation_id, m.article_id
        ), lignes AS (
            SELECT lr.retour_id AS operation_id, lc.article_id, SUM(lr.quantite) AS quantite
            FROM commandes_ligneretour lr
            JOIN commandes_lignelivraison lv ON lv.id = lr.ligne_livraison_id
            JOIN commandes_lignecommande lc ON lc.id = lv.ligne_commande_id
            GROUP BY lr.retour_id, lc.article_id
        )
        SELECT DISTINCT site.code, o.id
        FROM mouvements m
        FULL JOIN lignes l
            ON l.operation_id = m.operation_id AND l.article_id = m.article_id
        JOIN stock_operation o ON o.id = COALESCE(m.operation_id, l.operation_id)
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE m.operation_id IS NULL OR l.operation_id IS NULL
           OR m.nombre <> 1 OR m.quantite IS DISTINCT FROM l.quantite
    """,
    "retourné au-delà du livré d'une ligne de livraison": """
        SELECT DISTINCT site.code, ol.id
        FROM commandes_lignelivraison lv
        JOIN stock_operation ol ON ol.id = lv.livraison_id
        JOIN referentiels_site site ON site.id = ol.site_id
        WHERE lv.quantite < (SELECT SUM(lr.quantite) FROM commandes_ligneretour lr
                             WHERE lr.ligne_livraison_id = lv.id
                               AND NOT EXISTS (SELECT 1 FROM stock_operation x
                                               WHERE x.remplace_id = lr.retour_id))
    """,
    "ligne de retour d'une autre livraison que celle de son retour": """
        SELECT DISTINCT site.code, o.id
        FROM commandes_ligneretour lr
        JOIN commandes_retour r ON r.operation_id = lr.retour_id
        JOIN commandes_lignelivraison lv ON lv.id = lr.ligne_livraison_id
        JOIN stock_operation o ON o.id = r.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE lv.livraison_id <> r.livraison_id
    """,
    "retour daté avant sa livraison": """
        SELECT site.code, o.id
        FROM commandes_retour r
        JOIN stock_operation o ON o.id = r.operation_id
        JOIN stock_operation ol ON ol.id = r.livraison_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.date_reelle < ol.date_reelle
    """,
    # Annuler et remplacer les documents d'une commande (M-19, ADR 0020) : les retours d'une
    # livraison remplacée sont remplacés avec elle, et chaque corrigé reste dans sa commande.
    "retour non remplacé d'une livraison remplacée": """
        SELECT site.code, r.operation_id
        FROM commandes_retour r
        JOIN stock_operation o ON o.id = r.operation_id
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = r.livraison_id)
          AND NOT EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = r.operation_id)
    """,
    "retour corrigé hors de la livraison de son original et de la livraison corrigée": """
        SELECT site.code, r2.operation_id
        FROM commandes_retour r2
        JOIN stock_operation o2 ON o2.id = r2.operation_id
        JOIN commandes_retour r1 ON r1.operation_id = o2.remplace_id
        JOIN stock_operation l2 ON l2.id = r2.livraison_id
        JOIN referentiels_site site ON site.id = o2.site_id
        WHERE r2.livraison_id <> r1.livraison_id
          AND l2.remplace_id IS DISTINCT FROM r1.livraison_id
    """,
    "livraison ou annulation corrigée d'une autre commande que son original": """
        SELECT site.code, o2.id
        FROM (SELECT operation_id, commande_id FROM commandes_livraison
              UNION ALL
              SELECT operation_id, commande_id FROM commandes_annulation) d2
        JOIN stock_operation o2 ON o2.id = d2.operation_id
        JOIN (SELECT operation_id, commande_id FROM commandes_livraison
              UNION ALL
              SELECT operation_id, commande_id FROM commandes_annulation) d1
            ON d1.operation_id = o2.remplace_id
        JOIN referentiels_site site ON site.id = o2.site_id
        WHERE d1.commande_id <> d2.commande_id
    """,
    # Le numéro rendu est celui de la commande, non d'une opération.
    "livré et annulé au-delà du commandé d'une ligne de commande": """
        SELECT site.code, l.commande_id
        FROM commandes_lignecommande l
        JOIN commandes_commande c ON c.id = l.commande_id
        JOIN referentiels_site site ON site.id = c.magasin_id
        WHERE l.quantite < COALESCE(
              (SELECT SUM(ll.quantite) FROM commandes_lignelivraison ll
               WHERE ll.ligne_commande_id = l.id
                 AND NOT EXISTS (SELECT 1 FROM stock_operation x
                                 WHERE x.remplace_id = ll.livraison_id)), 0)
            + COALESCE(
              (SELECT SUM(la.quantite) FROM commandes_ligneannulation la
               WHERE la.ligne_commande_id = l.id
                 AND NOT EXISTS (SELECT 1 FROM stock_operation x
                                 WHERE x.remplace_id = la.annulation_id)), 0)
            - COALESCE(
              (SELECT SUM(lr.quantite) FROM commandes_ligneretour lr
               JOIN commandes_retour r ON r.operation_id = lr.retour_id
               JOIN commandes_lignelivraison lv ON lv.id = lr.ligne_livraison_id
               WHERE lv.ligne_commande_id = l.id AND r.cause = 'erreur_saisie'
                 AND NOT EXISTS (SELECT 1 FROM stock_operation x
                                 WHERE x.remplace_id = lr.retour_id)), 0)
    """,
}


# Chaque requête rend des lignes (site, opération) ; le libellé dit l'écart (M-18).
ECARTS_DES_REMPLACEMENTS = {
    "contre-passation sans document corrigé": """
        SELECT site.code, o.id
        FROM stock_operation o
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature = 'contre_passation'
          AND NOT EXISTS (SELECT 1 FROM stock_operation r WHERE r.remplace_id = o.annule_id)
    """,
    "document corrigé sans contre-passation de son original": """
        SELECT site.code, r.id
        FROM stock_operation r
        JOIN referentiels_site site ON site.id = r.site_id
        WHERE r.remplace_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM stock_operation o WHERE o.annule_id = r.remplace_id)
    """,
    "document corrigé d'une autre nature que son original": """
        SELECT site.code, r.id
        FROM stock_operation r
        JOIN stock_operation o ON o.id = r.remplace_id
        JOIN referentiels_site site ON site.id = r.site_id
        WHERE r.nature <> o.nature
    """,
    "contre-passation d'une autre date ou d'un autre site que son original": """
        SELECT site.code, c.id
        FROM stock_operation c
        JOIN stock_operation o ON o.id = c.annule_id
        JOIN referentiels_site site ON site.id = c.site_id
        WHERE c.date_reelle <> o.date_reelle OR c.site_id <> o.site_id
    """,
    # M-20 : un envoi reçu se remplace avec sa réception, et une réception avec son envoi.
    "envoi remplacé dont la réception n'est pas remplacée": """
        SELECT site.code, r.operation_id
        FROM stock_reception r
        JOIN stock_operation ro ON ro.id = r.operation_id
        JOIN referentiels_site site ON site.id = ro.site_id
        WHERE EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = r.transfert_id)
          AND NOT EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = r.operation_id)
    """,
    "réception remplacée dont l'envoi n'est pas remplacé": """
        SELECT site.code, r.operation_id
        FROM stock_reception r
        JOIN stock_operation ro ON ro.id = r.operation_id
        JOIN referentiels_site site ON site.id = ro.site_id
        WHERE EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = r.operation_id)
          AND NOT EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = r.transfert_id)
    """,
    "réception corrigée qui ne reçoit pas l'envoi corrigé de l'envoi de son original": """
        SELECT site.code, r2.operation_id
        FROM stock_reception r2
        JOIN stock_operation o2 ON o2.id = r2.operation_id
        JOIN stock_reception r1 ON r1.operation_id = o2.remplace_id
        JOIN stock_operation e2 ON e2.id = r2.transfert_id
        JOIN referentiels_site site ON site.id = o2.site_id
        WHERE e2.remplace_id IS DISTINCT FROM r1.transfert_id
    """,
    "envoi ou réception corrigé sans son détail": """
        SELECT site.code, o.id
        FROM stock_operation o
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.remplace_id IS NOT NULL
          AND ((o.nature = 'envoi'
                AND NOT EXISTS (SELECT 1 FROM stock_transfert t WHERE t.operation_id = o.id))
               OR (o.nature = 'reception'
                   AND NOT EXISTS (SELECT 1 FROM stock_reception r WHERE r.operation_id = o.id)))
    """,
    "contre-passation dont les mouvements ne sont pas l'inverse de ceux de son original": """
        SELECT DISTINCT site.code, c.id
        FROM stock_operation c
        JOIN stock_mouvement m ON m.operation_id IN (c.id, c.annule_id)
        JOIN referentiels_site site ON site.id = c.site_id
        WHERE c.nature = 'contre_passation'
        GROUP BY site.code, c.id, m.site_id, m.article_id, m.en_transit
        HAVING SUM(m.quantite) <> 0
    """,
}


# Chaque requête rend des lignes (site, opération) ; le libellé dit l'écart (M-24, ADR 0025).
ECARTS_DES_INVENTAIRES = {
    "opération inventaire dont les mouvements ne sont pas les écarts de ses lignes": """
        SELECT site.code, o.id
        FROM stock_operation o
        JOIN referentiels_site site ON site.id = o.site_id
        WHERE o.nature = 'inventaire' AND o.annule_id IS NULL AND EXISTS (
            (SELECT m.site_id, m.article_id, m.quantite, m.en_transit
             FROM stock_mouvement m WHERE m.operation_id = o.id
             EXCEPT
             SELECT i.site_id, l.article_id, l.quantite_comptee - l.stock_lu, false
             FROM stock_ligneinventaire l JOIN stock_inventaire i ON i.id = l.inventaire_id
             WHERE l.operation_id = o.id)
            UNION ALL
            (SELECT i.site_id, l.article_id, l.quantite_comptee - l.stock_lu, false
             FROM stock_ligneinventaire l JOIN stock_inventaire i ON i.id = l.inventaire_id
             WHERE l.operation_id = o.id
             EXCEPT
             SELECT m.site_id, m.article_id, m.quantite, m.en_transit
             FROM stock_mouvement m WHERE m.operation_id = o.id)
        )
    """,
    "ligne d'inventaire liée à une opération d'une autre nature ou d'un autre site": """
        SELECT site.code, o.id
        FROM stock_ligneinventaire l
        JOIN stock_inventaire i ON i.id = l.inventaire_id
        JOIN stock_operation o ON o.id = l.operation_id
        JOIN referentiels_site site ON site.id = i.site_id
        WHERE o.nature <> 'inventaire' OR o.site_id <> i.site_id
    """,
}


def ecarts_des_inventaires() -> list[tuple[str, str, int]]:
    """(écart, site, opération) pour chaque écart des inventaires (M-24)."""
    ecarts = []
    with connection.cursor() as curseur:
        for libelle, requete in ECARTS_DES_INVENTAIRES.items():
            curseur.execute(requete + " ORDER BY 1, 2")
            ecarts += [(libelle, *ligne) for ligne in curseur.fetchall()]
    return ecarts


def ecarts_des_remplacements() -> list[tuple[str, str, int]]:
    """(écart, site, opération) pour chaque écart des remplacements."""
    ecarts = []
    with connection.cursor() as curseur:
        for libelle, requete in ECARTS_DES_REMPLACEMENTS.items():
            curseur.execute(requete + " ORDER BY 1, 2")
            ecarts += [(libelle, *ligne) for ligne in curseur.fetchall()]
    return ecarts


def ecarts_des_commandes() -> list[tuple[str, str, int]]:
    """(écart, site, opération) pour chaque écart des livraisons, annulations et retours."""
    ecarts = []
    with connection.cursor() as curseur:
        for libelle, requete in ECARTS_DES_COMMANDES.items():
            curseur.execute(requete + " ORDER BY 1, 2")
            ecarts += [(libelle, *ligne) for ligne in curseur.fetchall()]
    return ecarts


def ecarts_de_transit() -> list[tuple[str, str, str, object, object]]:
    """(écart, site, article, quantité, envoi) pour chaque écart de transit."""
    ecarts = []
    with connection.cursor() as curseur:
        for libelle, requete in ECARTS_DE_TRANSIT.items():
            curseur.execute(requete + " ORDER BY 1, 2")
            ecarts += [(libelle, *ligne) for ligne in curseur.fetchall()]
    return ecarts


def soldes_negatifs() -> int:
    """Le nombre de (site, article) dont le stock présent est négatif (ADR 0027) : un
    constat, pas un écart ; `GET /stock` les montrera (A-30)."""
    with connection.cursor() as curseur:
        curseur.execute("SELECT COUNT(*) FROM stock_solde WHERE quantite < 0")
        return curseur.fetchone()[0]


def ecarts_de_solde() -> list[tuple[str, str, object, object]]:
    """(site, article, solde, somme des mouvements) pour chaque écart."""
    with connection.cursor() as curseur:
        curseur.execute(ECARTS)
        return curseur.fetchall()


class Command(BaseCommand):
    help = "Compare chaque solde à la somme de ses mouvements hors transit ; contrôle le transit."

    def handle(self, *args, **options) -> None:
        negatifs = soldes_negatifs()
        constat = f"Stocks négatifs : {negatifs} (ADR 0027 : un constat, pas un écart)."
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
        commandes = ecarts_des_commandes()
        for libelle, site, operation in commandes:
            self.stdout.write(
                f"Écart des commandes : {libelle} (opération n° {operation}) : site {site}"
            )
        remplacements = ecarts_des_remplacements()
        for libelle, site, operation in remplacements:
            self.stdout.write(
                f"Écart des remplacements : {libelle} (opération n° {operation}) : site {site}"
            )
        inventaires = ecarts_des_inventaires()
        for libelle, site, operation in inventaires:
            self.stdout.write(
                f"Écart des inventaires : {libelle} (opération n° {operation}) : site {site}"
            )
        if ecarts or transit or commandes or remplacements or inventaires:
            self.stdout.write(constat)
            raise CommandError(
                f"{len(ecarts)} écart(s) entre les soldes et les mouvements, "
                f"{len(transit)} écart(s) de transit, "
                f"{len(commandes)} écart(s) des livraisons, annulations et retours, "
                f"{len(remplacements)} écart(s) des remplacements, "
                f"{len(inventaires)} écart(s) des inventaires."
            )
        self.stdout.write(
            "Aucun écart entre les soldes et les mouvements, ni dans le transit, "
            "ni dans les livraisons, annulations et retours, ni dans les remplacements, "
            "ni dans les inventaires."
        )
        self.stdout.write(constat)
