from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models.functions import Upper

MESSAGE_IDENTIFIANT_PRIS = "Cet identifiant existe déjà (les majuscules ne comptent pas)."


class GestionnaireUtilisateurs(UserManager):
    """Retrouve un compte par son identifiant sans tenir compte de la casse (ADR 0010, T129).

    Sert à la connexion (`ModelBackend`) : « AWA » tapé sur un téléphone
    ouvre le compte « Awa ». L'index unique sur `upper(username)` garantit
    qu'un seul compte répond.
    """

    def get_by_natural_key(self, username):
        return self.get(**{f"{self.model.USERNAME_FIELD}__iexact": username})


class Utilisateur(AbstractUser):
    """Compte d'une personne qui se connecte (T3).

    Aucun champ ajouté : le rattachement aux sites vit dans `SiteAutorise`
    (ADR 0002). Ce modèle existe dès la première migration parce qu'on ne
    peut plus le changer ensuite sans recréer la base. Un compte ne se
    supprime jamais : on le désactive (ADR 0010).
    """

    objects = GestionnaireUtilisateurs()

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
        constraints = [
            models.UniqueConstraint(
                Upper("username"),
                name="utilisateur_identifiant_sans_casse_unique",
                violation_error_message=MESSAGE_IDENTIFIANT_PRIS,
            )
        ]


class SiteAutorise(models.Model):
    """Site sur lequel un utilisateur agit (H17, ADR 0002).

    Le chef n'y figure pas : il a le droit `acces_tous_sites`. Ce qu'un
    utilisateur lit et écrit se demande à `comptes.perimetre`, jamais à
    cette table directement.
    """

    # Ni un compte (ADR 0010) ni un site (T46) ne se suppriment : PROTECT le
    # redit côté Django (T50) ; en SQL, la clé étrangère refuse au commit.
    utilisateur = models.ForeignKey(
        Utilisateur,
        on_delete=models.PROTECT,
        related_name="rattachements",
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
