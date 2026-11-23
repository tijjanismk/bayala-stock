from django.contrib.auth.models import AbstractUser
from django.db import models


class Utilisateur(AbstractUser):
    """Compte d'une personne qui se connecte (T3).

    Aucun champ ajouté : le rattachement aux sites vit dans `SiteAutorise`
    (ADR 0002). Ce modèle existe dès la première migration parce qu'on ne
    peut plus le changer ensuite sans recréer la base.
    """

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"


class SiteAutorise(models.Model):
    """Site sur lequel un utilisateur agit (H17, ADR 0002).

    Le chef n'y figure pas : il a le droit `acces_tous_sites`. Ce qu'un
    utilisateur lit et écrit se demande à `comptes.perimetre`, jamais à
    cette table directement.
    """

    # Un rattachement n'a pas de sens sans son utilisateur ; un site ne se
    # supprime jamais (T46), PROTECT le redit côté Django (T50).
    utilisateur = models.ForeignKey(
        Utilisateur,
        on_delete=models.CASCADE,
        related_name="sites_autorises",
        verbose_name="utilisateur",
    )
    site = models.ForeignKey(
        "referentiels.Site",
        on_delete=models.PROTECT,
        related_name="utilisateurs_autorises",
        verbose_name="site",
    )

    class Meta:
        verbose_name = "site autorisé"
        verbose_name_plural = "sites autorisés"
        constraints = [
            models.UniqueConstraint(
                fields=["utilisateur", "site"],
                name="siteautorise_unique",
                violation_error_message="Ce site est déjà rattaché à cet utilisateur.",
            )
        ]
        permissions = [
            ("acces_tous_sites", "Agir sur tous les sites, y compris ceux créés plus tard"),
            ("voir_stock_tous_sites", "Voir les quantités en stock de tous les sites"),
        ]

    def __str__(self) -> str:
        return f"{self.utilisateur} — {self.site}"
