"""Admin des comptes : sites autorisés en ligne sur la fiche de l'utilisateur (ADR 0002, H38)."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from comptes.models import SiteAutorise, Utilisateur


class SiteAutoriseEnLigne(admin.TabularInline):
    # Tous les sites sont proposés, archivés compris : rester rattaché à un
    # site archivé garde la lecture de son historique (T51).
    model = SiteAutorise
    extra = 0
    verbose_name = "site autorisé"
    verbose_name_plural = "sites autorisés"


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    inlines = [SiteAutoriseEnLigne]
