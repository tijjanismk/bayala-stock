from django.apps import AppConfig


class ComptesConfig(AppConfig):
    name = "comptes"
    verbose_name = "Comptes"

    def ready(self):
        from comptes.connexion import brancher_signaux

        brancher_signaux()  # limite d'essais de connexion (ADR 0012)
