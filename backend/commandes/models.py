"""Commandes : demande d'un client à un magasin, et ses lignes (schéma, tables 11 et 12).

Une commande ne bouge aucun stock. Elle se modifie tant que `figee_le` est nulle,
puis elle est figée en entier (H6, ADR 0008, B9) ; la base tient cette règle
(déclencheurs « commande figée » de la migration `0001_initial`), même en SQL.
Ses modifications vont au journal d'audit, pas sa création ni ses premières
lignes (ADR 0005, T80). Le seul chemin d'écriture prévu est `commandes/services.py`.
Livraisons (tables 13 et 14) : M-7, insertion seule en base (ADR 0003) ;
annulations et retours viennent avec M-8 et M-9.
"""

from django.conf import settings
from django.db import models
from django.db.models.functions import Now

from referentiels.models import Article, Client, Site
from stock.models import QUANTITE, Operation


class Commande(models.Model):
    """Demande d'un client à un magasin, en quantités, sans prix (H3, H6)."""

    client = models.ForeignKey(
        Client, verbose_name="client", on_delete=models.PROTECT, related_name="commandes"
    )
    magasin = models.ForeignKey(
        Site, verbose_name="magasin", on_delete=models.PROTECT, related_name="commandes"
    )
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="auteur",
        on_delete=models.PROTECT,
        related_name="commandes",
    )
    date_reelle = models.DateTimeField("date réelle")
    date_saisie = models.DateTimeField("date de saisie", db_default=Now(), editable=False)
    # Nulle tant qu'une ligne a un reste à livrer (T28, T33) ; posée par M-7 et après.
    soldee_le = models.DateTimeField("soldée le", null=True, blank=True)
    # Posée par la première livraison ou annulation, sous le verrou ; ne change plus (ADR 0008).
    figee_le = models.DateTimeField("figée le", null=True, blank=True)
    cle = models.UUIDField("clé d'idempotence")  # ADR 0007, créée par l'écran ; unique (Meta)

    class Meta:
        verbose_name = "commande"
        verbose_name_plural = "commandes"
        ordering = ["-date_reelle", "-id"]
        default_permissions = ["view"]
        permissions = [("saisir_commande", "Créer et modifier une commande")]
        constraints = [
            # Nommée, pour que le service reconnaisse un doublon de clé (ADR 0007).
            models.UniqueConstraint(
                fields=["cle"],
                name="commandes_commande_cle_unique",
                violation_error_message="Cette commande est déjà enregistrée (même clé, ADR 0007).",
            ),
        ]
        indexes = [
            models.Index(fields=["magasin", "date_reelle"], name="cmd_magasin_date"),
            models.Index(fields=["client", "date_reelle"], name="cmd_client_date"),
            models.Index(
                fields=["magasin", "date_reelle"],
                condition=models.Q(soldee_le__isnull=True),
                name="cmd_magasin_date_non_soldee",
            ),
        ]

    def __str__(self) -> str:
        return f"commande n° {self.id}"


class LigneCommande(models.Model):
    """Un article et sa quantité ; le reste à livrer se calcule, jamais stocké (B12)."""

    commande = models.ForeignKey(
        Commande, verbose_name="commande", on_delete=models.PROTECT, related_name="lignes"
    )
    article = models.ForeignKey(
        Article, verbose_name="article", on_delete=models.PROTECT, related_name="lignes_commande"
    )
    quantite = models.DecimalField("quantité", **QUANTITE)

    class Meta:
        verbose_name = "ligne de commande"
        verbose_name_plural = "lignes de commande"
        ordering = ["commande", "id"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantite__gt=0),
                name="commandes_lignecommande_quantite_positive",
                violation_error_message="Une ligne de commande a une quantité positive.",
            ),
            models.UniqueConstraint(
                fields=["commande", "article"],
                name="commandes_lignecommande_article_une_fois",
                violation_error_message=(
                    "Un article ne figure qu'une fois dans une commande (H36)."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.article} : {self.quantite}"


class Livraison(models.Model):
    """Marchandise remise au client pour une commande ; plusieurs par commande (M-7).

    L'opération (nature `livraison`) porte le magasin, l'auteur et les dates ; le
    geste garantit sa nature et que son site est le magasin de la commande (T102).
    Insertion seule : la base refuse UPDATE et DELETE (ADR 0003)."""

    operation = models.OneToOneField(
        Operation,
        verbose_name="opération",
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="livraison",
    )
    commande = models.ForeignKey(
        Commande, verbose_name="commande", on_delete=models.PROTECT, related_name="livraisons"
    )

    class Meta:
        verbose_name = "livraison"
        verbose_name_plural = "livraisons"
        ordering = ["operation"]
        default_permissions = ["view"]
        permissions = [("livrer", "Livrer une commande")]

    def __str__(self) -> str:
        return f"livraison n° {self.pk}"


class LigneLivraison(models.Model):
    """Quantité livrée d'une ligne de commande ; le mouvement porte −quantite (ADR 0003)."""

    livraison = models.ForeignKey(
        Livraison, verbose_name="livraison", on_delete=models.PROTECT, related_name="lignes"
    )
    ligne_commande = models.ForeignKey(
        LigneCommande,
        verbose_name="ligne de commande",
        on_delete=models.PROTECT,
        related_name="lignes_livraison",
    )
    quantite = models.DecimalField("quantité", **QUANTITE)

    class Meta:
        verbose_name = "ligne de livraison"
        verbose_name_plural = "lignes de livraison"
        ordering = ["livraison", "id"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantite__gt=0),
                name="commandes_lignelivraison_quantite_positive",
                violation_error_message="Une ligne de livraison a une quantité positive.",
            ),
            models.UniqueConstraint(
                fields=["livraison", "ligne_commande"],
                name="commandes_lignelivraison_ligne_une_fois",
                violation_error_message="Une ligne de commande figure une fois par livraison.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ligne_commande} : {self.quantite} livrés"
