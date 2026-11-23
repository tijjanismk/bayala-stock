"""Référentiels : sites, articles, clients (schéma des données, tables 1 à 3).

La base tient les règles que l'admin pourrait contourner (T36, T45, T46) :
code immuable, nature d'un site immuable, parent d'un dépôt de nature
magasin, ni suppression ni changement d'identifiant. Les valeurs par défaut
sont aussi tenues par la base (`db_default`, T47).
Les déclencheurs sont dans la migration `0001_initial`.

Deux règles lisent le stock et vivent dans la migration de `stock` (T54) :
l'unité figée dès le premier mouvement (B1) et l'archivage refusé tant qu'il
reste un solde ou du transit (B3). Le contrôle d'archivage est aussi fait par
`clean()`, pour que l'admin affiche le refus au lieu d'une erreur. De même, un
client qui a une commande non soldée ne s'archive pas : déclencheur posé par la
migration de `commandes` (B3, T83), même contrôle dans `Client.clean()` ; et un
article qui a un reste à livrer, un magasin qui a une commande non soldée (M-7, H55).
"""

from decimal import Decimal

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Coalesce, Length, Trim
from django.db.models.lookups import GreaterThan

from metier.erreurs import RefusMetier
from metier.referentiels import (
    controler_archivable,
    controler_article_sans_reste,
    controler_client_archivable,
    controler_magasin_sans_commande_ouverte,
)


def controler_archivage(instance: models.Model, filtre: str) -> None:
    """Refuse d'archiver `instance` si elle a un solde ou du transit (B3, H44, T54).

    Ne contrôle que le passage à « archivé », comme le déclencheur. Les modèles
    du stock sont lus sans import : `stock` dépend de `referentiels`, jamais
    l'inverse.
    """
    if not instance.archive or instance.pk is None:
        return
    modele = type(instance)
    if not modele.objects.filter(pk=instance.pk, archive=False).exists():
        return  # déjà archivé
    Solde = apps.get_model("stock", "Solde")
    Mouvement = apps.get_model("stock", "Mouvement")
    solde_non_nul = Solde.objects.filter(**{filtre: instance.pk}).exclude(quantite=0).exists()
    en_transit = (
        Mouvement.objects.filter(**{filtre: instance.pk}, en_transit=True)
        .values("site_id", "article_id")
        .annotate(total=models.Sum("quantite"))
        .exclude(total=0)
        .exists()
    )
    # M-10 (T97) : envoi de ce site sans réception (transit sortant d'un site d'origine).
    transit_sortant = (
        filtre == "site_id"
        and apps.get_model("stock", "Transfert")
        .objects.filter(operation__site_id=instance.pk, reception__isnull=True)
        .exists()
    )
    try:
        controler_archivable(str(instance), solde_non_nul, en_transit, transit_sortant)
    except RefusMetier as refus:
        raise ValidationError(refus.message) from refus


def controler_reste_a_livrer(instance: models.Model) -> None:
    """Refuse d'archiver un article qui a un reste à livrer, ou un site qui a une commande
    non soldée (B3, H44, H55, M-7) : les mêmes règles que les déclencheurs
    `referentiels_*_reste_a_livrer()` de `commandes/0002`.

    Reste d'une ligne = commandé − livré − annulé + repris pour erreur (M-8, M-9), comme
    `commandes/0004`.
    Les modèles des commandes sont lus sans import : `commandes` dépend de `referentiels`.
    """
    if not instance.archive or instance.pk is None:
        return
    modele = type(instance)
    if not modele.objects.filter(pk=instance.pk, archive=False).exists():
        return  # déjà archivé
    try:
        if isinstance(instance, Site):
            Commande = apps.get_model("commandes", "Commande")
            ouverte = Commande.objects.filter(
                magasin_id=instance.pk, soldee_le__isnull=True
            ).exists()
            controler_magasin_sans_commande_ouverte(str(instance), ouverte)
        else:
            LigneCommande = apps.get_model("commandes", "LigneCommande")
            # Une sous-requête par cumul : deux `Sum` sur deux relations inverses dans un
            # même `annotate` gonfleraient les sommes. Le repris pour erreur (retours de
            # cause `erreur_saisie`) redevient dû (B12, H42).
            livre = _somme_par_ligne(apps.get_model("commandes", "LigneLivraison"))
            annule = _somme_par_ligne(apps.get_model("commandes", "LigneAnnulation"))
            repris = _somme_par_ligne(
                apps.get_model("commandes", "LigneRetour"),
                "ligne_livraison__ligne_commande",
                retour__cause="erreur_saisie",
            )
            reste = (
                LigneCommande.objects.filter(
                    article_id=instance.pk, commande__soldee_le__isnull=True
                )
                .annotate(livre=livre, annule=annule, repris=repris)
                .filter(quantite__gt=models.F("livre") + models.F("annule") - models.F("repris"))
                .exists()
            )
            controler_article_sans_reste(str(instance), reste)
    except RefusMetier as refus:
        raise ValidationError(refus.message) from refus


def _somme_par_ligne(modele, lien: str = "ligne_commande", **filtre) -> Coalesce:
    """Somme des quantités de `modele` liées par `lien` à une ligne de commande, restreintes
    par `filtre` (sous-requête corrélée, zéro si rien)."""
    somme = (
        modele.objects.filter(**{lien: models.OuterRef("pk")}, **filtre)
        .values(lien)
        .annotate(total=models.Sum("quantite"))
        .values("total")
    )
    return Coalesce(
        models.Subquery(somme, output_field=models.DecimalField()),
        models.Value(Decimal("0")),
        output_field=models.DecimalField(),
    )


def non_vide(champ: str, nom: str) -> models.CheckConstraint:
    """CHECK qui refuse une chaîne vide ou faite d'espaces (T39)."""
    return models.CheckConstraint(
        condition=GreaterThan(Length(Trim(champ)), 0),
        name=nom,
        violation_error_message=f"Le champ « {champ} » ne peut pas être vide.",
    )


class Site(models.Model):
    """Lieu qui détient du stock : magasin ou dépôt (H1, H2)."""

    class Nature(models.TextChoices):
        MAGASIN = "magasin", "magasin"
        DEPOT = "depot", "dépôt"

    code = models.CharField("code", max_length=10, unique=True)
    nom = models.CharField("nom", max_length=100, unique=True)
    nature = models.CharField("nature", max_length=10, choices=Nature.choices)
    magasin = models.ForeignKey(
        "self",
        verbose_name="magasin de rattachement",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="depots",
        help_text="Obligatoire pour un dépôt, vide pour un magasin.",
    )
    archive = models.BooleanField("archivé", default=False, db_default=False)

    class Meta:
        verbose_name = "site"
        verbose_name_plural = "sites"
        ordering = ["code"]
        permissions = [("gerer_sites", "Créer, modifier, archiver un site")]
        constraints = [
            non_vide("code", "referentiels_site_code_non_vide"),
            non_vide("nom", "referentiels_site_nom_non_vide"),
            models.CheckConstraint(
                condition=models.Q(nature__in=["magasin", "depot"]),
                name="referentiels_site_nature_valide",
            ),
            models.CheckConstraint(
                condition=models.Q(nature="magasin", magasin__isnull=True)
                | models.Q(nature="depot", magasin__isnull=False),
                name="referentiels_site_magasin_selon_nature",
                violation_error_message=(
                    "Un dépôt est rattaché à un magasin ; un magasin n'a pas de rattachement."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.nom}"

    def clean(self) -> None:
        # Le même contrôle que le CHECK, pour que l'admin affiche l'erreur
        # même quand `nature` est en lecture seule (T37).
        if self.nature == self.Nature.DEPOT and self.magasin_id is None:
            raise ValidationError({"magasin": "Un dépôt doit être rattaché à un magasin."})
        if self.nature == self.Nature.MAGASIN and self.magasin_id is not None:
            raise ValidationError({"magasin": "Un magasin n'est rattaché à aucun site."})
        controler_archivage(self, "site_id")
        controler_reste_a_livrer(self)


class Article(models.Model):
    """Marchandise suivie : code, nom, une seule unité (H14)."""

    code = models.CharField("code", max_length=30, unique=True)
    nom = models.CharField("nom", max_length=200)
    unite = models.CharField("unité", max_length=20, default="pièce", db_default="pièce")
    archive = models.BooleanField("archivé", default=False, db_default=False)

    class Meta:
        verbose_name = "article"
        verbose_name_plural = "articles"
        ordering = ["code"]
        permissions = [
            ("gerer_articles", "Créer, modifier, archiver un article"),
            ("importer_referentiels", "Importer articles et clients"),
        ]
        constraints = [
            non_vide("code", "referentiels_article_code_non_vide"),
            non_vide("nom", "referentiels_article_nom_non_vide"),
            non_vide("unite", "referentiels_article_unite_non_vide"),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.nom}"

    def clean(self) -> None:
        # Le même refus que le déclencheur « unité figée » (B1), lisible dans l'admin.
        if (
            self.pk is not None
            and Article.objects.filter(pk=self.pk).exclude(unite=self.unite).exists()
            and apps.get_model("stock", "Mouvement").objects.filter(article_id=self.pk).exists()
        ):
            raise ValidationError(
                f"L'unité de « {self} » est figée : l'article a déjà des mouvements."
            )
        controler_archivage(self, "article_id")
        controler_reste_a_livrer(self)


class Client(models.Model):
    """Revendeur commun à tous les magasins (H26) : nom, téléphone, quartier (H27)."""

    nom = models.CharField("nom", max_length=200)
    telephone = models.CharField("téléphone", max_length=30, blank=True, default="", db_default="")
    quartier = models.CharField("quartier", max_length=100, blank=True, default="", db_default="")
    archive = models.BooleanField("archivé", default=False, db_default=False)

    class Meta:
        verbose_name = "client"
        verbose_name_plural = "clients"
        ordering = ["nom"]
        permissions = [("gerer_clients", "Créer, modifier, archiver un client")]
        constraints = [non_vide("nom", "referentiels_client_nom_non_vide")]

    def __str__(self) -> str:
        return self.nom

    def clean(self) -> None:
        # Le même refus que le déclencheur de la migration de commandes (B3, T83) ;
        # Commande est lue sans import : `commandes` dépend de `referentiels`.
        if not self.archive or self.pk is None:
            return
        if not Client.objects.filter(pk=self.pk, archive=False).exists():
            return  # déjà archivé
        Commande = apps.get_model("commandes", "Commande")
        non_soldee = Commande.objects.filter(client_id=self.pk, soldee_le__isnull=True).exists()
        try:
            controler_client_archivable(str(self), non_soldee)
        except RefusMetier as refus:
            raise ValidationError(refus.message) from refus
