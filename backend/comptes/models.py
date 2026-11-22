from django.contrib.auth.models import AbstractUser


class Utilisateur(AbstractUser):
    """Compte d'une personne qui se connecte (T3).

    Aucun champ ajouté pour l'instant : le rattachement aux sites (H17)
    viendra avec le modèle de données (phase 3). Ce modèle existe dès la
    première migration parce qu'on ne peut plus le changer ensuite sans
    recréer la base.
    """

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
