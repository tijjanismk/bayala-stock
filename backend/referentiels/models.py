"""Référentiels : sites, articles, clients (schéma des données, tables 1 à 3).

La base tient les règles que l'admin pourrait contourner (T36, T45, T46) :
code immuable, nature d'un site immuable, parent d'un dépôt de nature
magasin, ni suppression ni changement d'identifiant. Les valeurs par défaut
sont aussi tenues par la base (`db_default`, T47).
Les déclencheurs sont dans la migration `0001_initial`.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Length, Trim
from django.db.models.lookups import GreaterThan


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
