"""Stock : opérations, mouvements, soldes, transferts (ADR 0003, 0004 ; schéma, tables 6 à 10).

La base tient les règles (déclencheurs de la migration `0001_initial`) :
- Operation et Mouvement ne reçoivent que des insertions, même en SQL brut ;
- Solde est tenu par un déclencheur à chaque mouvement hors transit (T53) ;
  Python ne l'écrit jamais (ADR 0004) ;
- l'unité d'un article est figée dès son premier mouvement (B1), et un site ou
  un article qui a un solde ou du transit ne s'archive pas (B3, T54), ni un site
  qui a un envoi non reçu (migration `0004`, T97) ;
- Transfert et Reception ne reçoivent que des insertions (`0004`) ;
- un déplacement et ses lignes changent tant qu'il est brouillon, plus ensuite, et ne
  s'effacent pas (`0008`, ADR 0024) ; ils vont au journal d'audit (ADR 0005).
Les permissions se réduisent à « voir » (T26) ; l'admin est en lecture seule.
Le seul service qui écrit les opérations est `stock/services.py` (M-3).
"""

from django.conf import settings
from django.db import models
from django.db.models.functions import Length, Now, Trim
from django.db.models.lookups import GreaterThan

from metier import deplacements as regles
from metier.numeros import numero_deplacement
from referentiels.models import Article, Site

QUANTITE = {"max_digits": 12, "decimal_places": 3}  # numeric(12,3) (H15, T22)


class Nature(models.TextChoices):
    """Nature d'une opération : ce que chaque geste écrit est dans l'ADR 0003."""

    STOCK_INITIAL = "stock_initial", "stock initial"
    ENTREE = "entree", "entrée"
    CORRECTION = "correction", "correction"
    LIVRAISON = "livraison", "livraison"
    ANNULATION = "annulation", "annulation du non-livré"
    RETOUR = "retour", "retour"
    ENVOI = "envoi", "envoi"
    RECEPTION = "reception", "réception"
    CONTRE_PASSATION = "contre_passation", "contre-passation"  # ADR 0020, M-18


# Natures dont le motif est obligatoire (H5, H9, H13, ADR 0020).
AVEC_MOTIF = [Nature.CORRECTION, Nature.ANNULATION, Nature.RETOUR, Nature.CONTRE_PASSATION]


class Operation(models.Model):
    """Geste validé et tracé : qui, où, quand (deux dates), pourquoi (ADR 0003)."""

    Nature = Nature

    nature = models.CharField("nature", max_length=20, choices=Nature.choices)
    site = models.ForeignKey(
        Site, verbose_name="site", on_delete=models.PROTECT, related_name="operations"
    )
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="auteur",
        on_delete=models.PROTECT,
        related_name="operations",
    )
    date_reelle = models.DateTimeField("date réelle")
    date_saisie = models.DateTimeField("date de saisie", db_default=Now(), editable=False)
    motif = models.TextField("motif", blank=True, default="", db_default="")
    reference = models.CharField("référence", max_length=200, blank=True, default="", db_default="")
    cle = models.UUIDField("clé d'idempotence")  # ADR 0007, créée par l'écran ; unique (Meta)
    # Annuler et remplacer (ADR 0020, M-18) : les liens sont posés à l'insertion de la
    # contre-passation et du document corrigé, car l'original ne change jamais. Uniques :
    # un original n'est remplacé qu'une fois. Lus à l'envers : `remplacee_par`,
    # `contre_passee_par`.
    remplace = models.OneToOneField(
        "self",
        verbose_name="remplace",
        null=True,
        blank=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="remplacee_par",
    )
    annule = models.OneToOneField(
        "self",
        verbose_name="annule",
        null=True,
        blank=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="contre_passee_par",
    )

    class Meta:
        verbose_name = "opération"
        verbose_name_plural = "opérations"
        ordering = ["-date_reelle", "-id"]
        default_permissions = ["view"]
        # Antidater : lus par le service (M-3, T34, T70) ; entrée et correction : lus par
        # leurs gestes (M-4, T75) ; libellés du schéma.
        permissions = [
            ("antidater", "Saisir à la date de la veille ou de l'avant-veille, sur ses sites"),
            ("antidater_long", "Saisir jusqu'à sept jours en arrière"),
            ("saisir_entree", "Enregistrer une entrée"),  # M-4, H8
            ("corriger_stock", "Corriger le stock"),  # M-4, H9
            # Déclarés par M-4 pour M-5 et M-10 : une seule migration du stock en vol (T79).
            ("importer_stock_initial", "Importer le stock initial"),  # M-5, H10
            ("envoyer_transfert", "Envoyer un transfert"),  # M-10, H11
            ("recevoir_transfert", "Recevoir un transfert"),  # M-10, H11
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(nature__in=Nature.values),
                name="stock_operation_nature_valide",
            ),
            models.CheckConstraint(
                condition=~models.Q(nature__in=[n.value for n in AVEC_MOTIF])
                | models.Q(GreaterThan(Length(Trim("motif")), 0)),
                name="stock_operation_motif_obligatoire",
                violation_error_message=(
                    "Une correction, une annulation, un retour ou une contre-passation "
                    "porte un motif."
                ),
            ),
            # Nommée, pour que M-3 reconnaisse un doublon de clé par `constraint_name`.
            models.UniqueConstraint(
                fields=["cle"],
                name="stock_operation_cle_unique",
                violation_error_message="Ce geste est déjà enregistré (même clé, ADR 0007).",
            ),
            # Un stock initial corrigé (`remplace` non nul) vient après l'original (ADR 0020).
            models.UniqueConstraint(
                fields=["site"],
                condition=models.Q(nature="stock_initial", remplace__isnull=True),
                name="stock_operation_un_stock_initial_par_site",
                violation_error_message="Ce site a déjà son stock initial (H34).",
            ),
            # Une contre-passation annule un original ; elle ne remplace rien (ADR 0020).
            models.CheckConstraint(
                condition=models.Q(nature="contre_passation", annule__isnull=False)
                | models.Q(~models.Q(nature="contre_passation"), annule__isnull=True),
                name="stock_operation_annule_si_contre_passation",
                violation_error_message="Seule une contre-passation annule un original.",
            ),
            models.CheckConstraint(
                condition=models.Q(remplace__isnull=True) | ~models.Q(nature="contre_passation"),
                name="stock_operation_contre_passation_sans_remplace",
                violation_error_message="Une contre-passation ne remplace rien.",
            ),
        ]
        indexes = [
            models.Index(fields=["site", "date_reelle"], name="stock_op_site_date"),
            models.Index(fields=["nature", "date_reelle"], name="stock_op_nature_date"),
            models.Index(fields=["auteur", "date_saisie"], name="stock_op_auteur_saisie"),
        ]

    def __str__(self) -> str:
        return f"{self.get_nature_display()} n° {self.id}"


class Mouvement(models.Model):
    """Variation de stock écrite par une opération : le grand livre (ADR 0003)."""

    operation = models.ForeignKey(
        Operation, verbose_name="opération", on_delete=models.PROTECT, related_name="mouvements"
    )
    site = models.ForeignKey(
        Site, verbose_name="site", on_delete=models.PROTECT, related_name="mouvements"
    )
    article = models.ForeignKey(
        Article, verbose_name="article", on_delete=models.PROTECT, related_name="mouvements"
    )
    quantite = models.DecimalField("quantité", **QUANTITE)
    en_transit = models.BooleanField("en transit", default=False, db_default=False)
    date_reelle = models.DateTimeField("date réelle")  # copie de celle de l'opération

    class Meta:
        verbose_name = "mouvement"
        verbose_name_plural = "mouvements"
        ordering = ["date_reelle", "id"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(quantite=0),
                name="stock_mouvement_quantite_non_nulle",
                violation_error_message="Un mouvement a une quantité non nulle.",
            ),
            models.UniqueConstraint(
                fields=["operation", "site", "article", "en_transit"],
                name="stock_mouvement_article_une_fois",
                violation_error_message=(
                    "Un article ne figure qu'une fois par opération, site et état (B8)."
                ),
            ),
        ]
        indexes = [
            models.Index(
                fields=["site", "article", "date_reelle", "id"], name="stock_mvt_site_art_date"
            ),
            models.Index(fields=["article", "date_reelle", "id"], name="stock_mvt_art_date"),
            models.Index(fields=["date_reelle"], name="stock_mvt_date"),
            models.Index(
                fields=["site", "article"],
                condition=models.Q(en_transit=True),
                name="stock_mvt_transit",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantite:+} {self.article.code} sur {self.site.code}"


class Solde(models.Model):
    """Stock présent d'un article sur un site, hors transit, tenu par la base (ADR 0004)."""

    site = models.ForeignKey(
        Site, verbose_name="site", on_delete=models.PROTECT, related_name="soldes"
    )
    article = models.ForeignKey(
        Article, verbose_name="article", on_delete=models.PROTECT, related_name="soldes"
    )
    quantite = models.DecimalField("quantité", db_default=0, **QUANTITE)

    class Meta:
        verbose_name = "solde"
        verbose_name_plural = "soldes"
        ordering = ["site", "article"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantite__gte=0),
                name="stock_solde_quantite_positive",
                violation_error_message="Le stock ne descend pas sous zéro (H7).",
            ),
            models.UniqueConstraint(fields=["site", "article"], name="stock_solde_site_article"),
        ]

    def __str__(self) -> str:
        return f"{self.article.code} sur {self.site.code} : {self.quantite}"


class Transfert(models.Model):
    """Détail d'un envoi du site A (celui de l'opération) vers le site B (H11, H12 ; M-10).

    Les quantités envoyées sont les mouvements en transit de l'opération, sur B.
    « En transit » tant qu'aucune réception n'existe, « reçu » ensuite. Insertion seule.
    """

    operation = models.OneToOneField(
        Operation,
        verbose_name="envoi",
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="transfert",
    )
    site_destination = models.ForeignKey(
        Site,
        verbose_name="site de destination",
        on_delete=models.PROTECT,
        related_name="transferts_recus",
    )

    class Meta:
        verbose_name = "transfert"
        verbose_name_plural = "transferts"
        ordering = ["-operation"]
        default_permissions = ["view"]  # droits des gestes sur Operation (T79)

    def __str__(self) -> str:
        return f"transfert n° {self.pk}"


class Reception(models.Model):
    """Clôt un envoi, une seule fois : faite par B, ou par A pour un retour à l'expéditeur
    (H33). L'écart (envoyé − reçu) quitte le stock total ici, avec un motif (H37)."""

    operation = models.OneToOneField(
        Operation,
        verbose_name="réception",
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="reception",
    )
    transfert = models.OneToOneField(  # unique : une seule réception par envoi (H11)
        Transfert, verbose_name="transfert", on_delete=models.PROTECT, related_name="reception"
    )

    class Meta:
        verbose_name = "réception"
        verbose_name_plural = "réceptions"
        ordering = ["-operation"]
        default_permissions = ["view"]

    def __str__(self) -> str:
        return f"réception n° {self.pk}"


class Deplacement(models.Model):
    """Déplacement de marchandise d'un site à un autre, préparé en brouillon puis validé ou
    rejeté (ADR 0024, M-23).

    Le brouillon n'écrit aucun stock. La validation écrit l'envoi et sa réception entière
    (`stock/deplacements.py`) et pose `envoi`. Validé ou rejeté, il ne change plus, et il ne
    s'efface jamais (déclencheurs de `0008`). `validateur` : qui a validé ou rejeté.
    """

    class Etat(models.TextChoices):
        BROUILLON = regles.BROUILLON, "brouillon"
        VALIDE = regles.VALIDE, "validé"
        REJETE = regles.REJETE, "rejeté"

    origine = models.ForeignKey(
        Site, verbose_name="origine", on_delete=models.PROTECT, related_name="deplacements_partis"
    )
    destination = models.ForeignKey(
        Site,
        verbose_name="destination",
        on_delete=models.PROTECT,
        related_name="deplacements_arrives",
    )
    etat = models.CharField(
        "état", max_length=10, choices=Etat.choices, default=Etat.BROUILLON, db_default="brouillon"
    )
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="auteur",
        on_delete=models.PROTECT,
        related_name="deplacements_prepares",
    )
    validateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="validé ou rejeté par",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deplacements_decides",
    )
    motif_rejet = models.TextField("motif du rejet", blank=True, default="", db_default="")
    cree_le = models.DateTimeField("préparé le", db_default=Now(), editable=False)
    modifie_le = models.DateTimeField("modifié le", db_default=Now())
    decide_le = models.DateTimeField("validé ou rejeté le", null=True, blank=True)
    # Clé d'idempotence de la préparation (ADR 0007, T821) ; celle de la validation est la
    # clé de l'opération d'envoi (T823).
    cle = models.UUIDField("clé d'idempotence")
    envoi = models.OneToOneField(
        "Transfert",
        verbose_name="envoi écrit",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deplacement",
    )

    class Meta:
        verbose_name = "déplacement"
        verbose_name_plural = "déplacements"
        ordering = ["-cree_le", "-id"]
        default_permissions = ["view"]
        permissions = [("valider_deplacement", "Valider ou rejeter un déplacement")]  # ADR 0024
        constraints = [
            models.CheckConstraint(
                condition=models.Q(etat__in=regles.ETATS), name="stock_deplacement_etat_valide"
            ),
            models.CheckConstraint(
                condition=~models.Q(origine=models.F("destination")),
                name="stock_deplacement_deux_sites",
                violation_error_message="Un déplacement va vers un autre site (H12).",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    etat=regles.BROUILLON,
                    validateur__isnull=True,
                    decide_le__isnull=True,
                    envoi__isnull=True,
                    motif_rejet="",
                )
                | models.Q(
                    etat=regles.VALIDE,
                    validateur__isnull=False,
                    decide_le__isnull=False,
                    envoi__isnull=False,
                    motif_rejet="",
                )
                | models.Q(
                    GreaterThan(Length(Trim("motif_rejet")), 0),
                    etat=regles.REJETE,
                    validateur__isnull=False,
                    decide_le__isnull=False,
                    envoi__isnull=True,
                ),
                name="stock_deplacement_etat_coherent",
                violation_error_message=(
                    "Un déplacement validé porte son envoi ; un déplacement rejeté, son motif."
                ),
            ),
            models.UniqueConstraint(fields=["cle"], name="stock_deplacement_cle_unique"),
        ]
        indexes = [models.Index(fields=["etat", "cree_le"], name="stock_depl_etat_cree")]

    def __str__(self) -> str:
        return f"déplacement {self.numero}"

    @property
    def numero(self) -> str:
        return numero_deplacement(self.pk)


class LigneDeplacement(models.Model):
    """Un article d'un déplacement et sa quantité ; une fois par déplacement (B8)."""

    deplacement = models.ForeignKey(
        Deplacement, verbose_name="déplacement", on_delete=models.PROTECT, related_name="lignes"
    )
    article = models.ForeignKey(
        Article,
        verbose_name="article",
        on_delete=models.PROTECT,
        related_name="lignes_deplacement",
    )
    quantite = models.DecimalField("quantité", **QUANTITE)

    class Meta:
        verbose_name = "ligne de déplacement"
        verbose_name_plural = "lignes de déplacement"
        ordering = ["deplacement", "id"]
        default_permissions = ["view"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantite__gt=0),
                name="stock_lignedeplacement_quantite_positive",
                violation_error_message="Une quantité doit être strictement positive.",
            ),
            models.UniqueConstraint(
                fields=["deplacement", "article"],
                name="stock_lignedeplacement_article_une_fois",
                violation_error_message="Un article ne figure qu'une fois par déplacement (B8).",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantite} {self.article.code}"
