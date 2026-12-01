"""Commandes : demande d'un client à un magasin, et ses lignes (schéma, tables 11 et 12).

Une commande ne bouge aucun stock. Elle se modifie tant que `figee_le` est nulle,
puis elle est figée en entier (H6, ADR 0008, B9) ; la base tient cette règle
(déclencheurs « commande figée » de la migration `0001_initial`), même en SQL.
Ses modifications vont au journal d'audit, pas sa création ni ses premières
lignes (ADR 0005, T80). Le seul chemin d'écriture prévu est `commandes/services.py`.
Chaque ligne porte son site, magasin ou dépôt de la commande, jugé par le service et par la
base (`0008`, ADR 0022).
Livraisons (tables 13 et 14) : M-7 ; annulations du non-livré (tables 15 et 16) :
M-8 ; retours (tables 17 et 18) : M-9 ; insertion seule en base (ADR 0003).
"""

from django.conf import settings
from django.db import models
from django.db.models.functions import Now

from metier.commandes import CAUSES_ANNULATION, CAUSES_RETOUR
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
    # Ce que dit la pièce de l'autre logiciel (ADR 0019) : libre, nulle, non unique, jamais ''.
    # Seule colonne, avec `soldee_le`, que le déclencheur de figeage laisse changer (`0007`) ;
    # après le figeage, le service la réserve au superutilisateur (ADR 0020).
    reference = models.CharField(  # noqa: DJ001 : NULL voulu, la base refuse '' (ADR 0019)
        "référence", max_length=50, null=True, blank=True
    )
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
            models.CheckConstraint(
                condition=~models.Q(reference=""),
                name="commandes_commande_reference_non_vide",
                violation_error_message="La référence d'une commande n'est jamais vide (ADR 0019).",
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
            models.Index(fields=["reference"], name="cmd_reference"),
        ]

    def __str__(self) -> str:
        return f"commande n° {self.id}"


class LigneCommande(models.Model):
    """Un article, son site et sa quantité ; le reste à livrer se calcule, jamais stocké
    (B12). Un article sorti de deux sites fait deux lignes (ADR 0022)."""

    commande = models.ForeignKey(
        Commande, verbose_name="commande", on_delete=models.PROTECT, related_name="lignes"
    )
    article = models.ForeignKey(
        Article, verbose_name="article", on_delete=models.PROTECT, related_name="lignes_commande"
    )
    # Le site d'où la ligne se livre : le magasin de la commande ou l'un de ses dépôts, jugé
    # par le service et par la base (`0008`) ; ne change plus une fois la commande figée.
    # Il dit où, pas combien est promis : rien n'est réservé (ADR 0022).
    site = models.ForeignKey(
        Site, verbose_name="site", on_delete=models.PROTECT, related_name="lignes_commande"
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
                fields=["commande", "article", "site"],
                name="commandes_lignecommande_article_site_une_fois",
                violation_error_message=(
                    "Un article ne figure qu'une fois par site dans une commande (H36, ADR 0022)."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.article} ({self.site}) : {self.quantite}"


class Livraison(models.Model):
    """Marchandise remise au client pour une commande ; plusieurs par commande (M-7), et
    un geste peut en écrire une par site touché (M-15, ADR 0015).

    L'opération (nature `livraison`) porte le site, l'auteur et les dates ; le geste
    garantit sa nature ; son site est le magasin de la commande ou l'un de ses dépôts,
    jugé par le geste et par la base (`commandes/0006`).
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


class Annulation(models.Model):
    """Annulation du non-livré : geste explicite, jamais automatique, qui solde tout ou
    partie du reste d'une commande (M-8, H5, H43).

    L'opération (nature `annulation`, site = magasin de la commande) porte l'auteur, les
    dates et le motif ; elle n'écrit aucun mouvement. Le geste garantit sa nature et son
    site (`commandes/annulations.py`). La base refuse une cause absente ou inconnue (B11)
    et toute modification ou suppression (ADR 0003)."""

    class Cause(models.TextChoices):
        RUPTURE = "rupture", "rupture de stock"
        CLIENT = "client", "le client renonce"
        ERREUR = "erreur", "erreur de commande"

    operation = models.OneToOneField(
        Operation,
        verbose_name="opération",
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="annulation",
    )
    commande = models.ForeignKey(
        Commande, verbose_name="commande", on_delete=models.PROTECT, related_name="annulations"
    )
    cause = models.CharField("cause", max_length=10, choices=Cause.choices)

    class Meta:
        verbose_name = "annulation du non-livré"
        verbose_name_plural = "annulations du non-livré"
        ordering = ["operation"]
        default_permissions = ["view"]
        permissions = [("annuler_non_livre", "Annuler le non-livré")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cause__in=CAUSES_ANNULATION),
                name="commandes_annulation_cause_connue",
                violation_error_message=(
                    "Une annulation porte une cause : rupture, client ou erreur (B11)."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"annulation n° {self.pk}"


class LigneAnnulation(models.Model):
    """Quantité annulée d'une ligne de commande ; aucun mouvement (H5). Source du rapport
    des ruptures (cause `rupture`, B11)."""

    annulation = models.ForeignKey(
        Annulation, verbose_name="annulation", on_delete=models.PROTECT, related_name="lignes"
    )
    ligne_commande = models.ForeignKey(
        LigneCommande,
        verbose_name="ligne de commande",
        on_delete=models.PROTECT,
        related_name="lignes_annulation",
    )
    quantite = models.DecimalField("quantité", **QUANTITE)

    class Meta:
        verbose_name = "ligne d'annulation"
        verbose_name_plural = "lignes d'annulation"
        ordering = ["annulation", "id"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantite__gt=0),
                name="commandes_ligneannulation_quantite_positive",
                violation_error_message="Une ligne d'annulation a une quantité positive.",
            ),
            models.UniqueConstraint(
                fields=["annulation", "ligne_commande"],
                name="commandes_ligneannulation_ligne_une_fois",
                violation_error_message="Une ligne de commande figure une fois par annulation.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ligne_commande} : {self.quantite} annulés"


class Retour(models.Model):
    """Marchandise rendue, rattachée à une livraison (M-9, H13), remise en stock du magasin
    qui a livré (H32).

    L'opération (nature `retour`, site = celui de la livraison) porte l'auteur, les dates
    et le motif ; ses mouvements valent +quantité par ligne. Cause `client` : le reste à
    livrer ne change pas ; cause `erreur_saisie` (reprise pour erreur) : il est rouvert
    (B12, H42, ADR 0008). Le geste garantit nature et site (`commandes/retours.py`) ; la
    base refuse une cause absente ou inconnue (B12) et toute modification ou suppression
    (ADR 0003)."""

    class Cause(models.TextChoices):
        CLIENT = "client", "rendu par le client"
        ERREUR_SAISIE = "erreur_saisie", "reprise pour erreur de saisie"

    operation = models.OneToOneField(
        Operation,
        verbose_name="opération",
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="retour",
    )
    livraison = models.ForeignKey(
        Livraison, verbose_name="livraison", on_delete=models.PROTECT, related_name="retours"
    )
    cause = models.CharField("cause", max_length=15, choices=Cause.choices)

    class Meta:
        verbose_name = "retour"
        verbose_name_plural = "retours"
        ordering = ["operation"]
        default_permissions = ["view"]
        permissions = [("recevoir_retour", "Recevoir un retour")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cause__in=CAUSES_RETOUR),
                name="commandes_retour_cause_connue",
                violation_error_message=(
                    "Un retour porte une cause : client ou erreur_saisie (B12)."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"retour n° {self.pk}"


class LigneRetour(models.Model):
    """Quantité rendue d'une ligne de livraison ; le mouvement porte +quantite (ADR 0003).
    Au plus livré − déjà retourné, causes confondues (service, sous le verrou de la
    commande, B10)."""

    retour = models.ForeignKey(
        Retour, verbose_name="retour", on_delete=models.PROTECT, related_name="lignes"
    )
    ligne_livraison = models.ForeignKey(
        LigneLivraison,
        verbose_name="ligne de livraison",
        on_delete=models.PROTECT,
        related_name="lignes_retour",
    )
    quantite = models.DecimalField("quantité", **QUANTITE)

    class Meta:
        verbose_name = "ligne de retour"
        verbose_name_plural = "lignes de retour"
        ordering = ["retour", "id"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantite__gt=0),
                name="commandes_ligneretour_quantite_positive",
                violation_error_message="Une ligne de retour a une quantité positive.",
            ),
            models.UniqueConstraint(
                fields=["retour", "ligne_livraison"],
                name="commandes_ligneretour_ligne_une_fois",
                violation_error_message="Une ligne de livraison figure une fois par retour.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ligne_livraison} : {self.quantite} rendus"
