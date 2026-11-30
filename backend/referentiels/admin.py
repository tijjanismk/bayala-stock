"""Admin des référentiels (H38) : le formulaire arrête l'erreur, la base reste le filet (T37)."""

from django.contrib import admin
from django.db.models import Q

from comptes.admin import ReserveAuxSuperutilisateurs
from config.admin_texte import colonne_oui_non
from referentiels.models import Article, Client, Site, Unite


class SansSuppression(admin.ModelAdmin):
    """On archive, on ne supprime pas (conventions, T37)."""

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Site)
class SiteAdmin(SansSuppression):
    list_display = ["code", "nom", "nature", "magasin", "archivee"]
    list_filter = ["nature", "archive"]
    archivee = colonne_oui_non("archive", "Archivée")
    search_fields = ["code", "nom"]

    def get_readonly_fields(self, request, obj=None):
        # Le code est donné par le serveur (ADR 0017) ; la nature est saisie une fois (B2).
        return ["code", "nature"] if obj else ["code"]

    def get_form(self, request, obj=None, **kwargs):
        # Parent : un magasin non archivé, ou le magasin actuel du dépôt, même
        # archivé, pour que la fiche reste modifiable.
        form = super().get_form(request, obj, **kwargs)
        if "magasin" not in form.base_fields:  # fiche en lecture seule, sans `change_site`
            return form
        choix = Q(nature=Site.Nature.MAGASIN, archive=False)
        if obj and obj.magasin_id:
            choix |= Q(id=obj.magasin_id)
        form.base_fields["magasin"].queryset = Site.objects.filter(choix)
        return form


@admin.register(Article)
class ArticleAdmin(SansSuppression):
    list_display = ["code", "nom", "unite", "archive_en_mots"]
    archive_en_mots = colonne_oui_non("archive", "Archivé")
    list_filter = ["archive"]
    search_fields = ["code", "nom"]
    readonly_fields = ["code"]  # donné par le serveur (ADR 0017)

    def get_form(self, request, obj=None, **kwargs):
        # Une unité archivée n'est plus proposée, sauf celle que l'article porte déjà.
        form = super().get_form(request, obj, **kwargs)
        if "unite" in form.base_fields:
            choix = Q(archive=False)
            if obj:
                choix |= Q(nom=obj.unite_id)
            form.base_fields["unite"].queryset = Unite.objects.filter(choix)
        return form


@admin.register(Client)
class ClientAdmin(SansSuppression):
    list_display = ["code", "nom", "telephone", "quartier", "archive_en_mots"]
    archive_en_mots = colonne_oui_non("archive", "Archivé")
    readonly_fields = ["code"]  # donné par le serveur (ADR 0018)
    list_filter = ["archive"]
    search_fields = ["code", "nom", "telephone", "quartier"]


@admin.register(Unite)
class UniteAdmin(ReserveAuxSuperutilisateurs, SansSuppression):
    """Unités des articles (ADR 0017, 0010) : superutilisateurs seuls ; le nom ne change
    pas (déclencheur), on archive."""

    list_display = ["nom", "archive_en_mots"]
    archive_en_mots = colonne_oui_non("archive", "Archivé")
    list_filter = ["archive"]
    search_fields = ["nom"]

    def get_readonly_fields(self, request, obj=None):
        return ["nom"] if obj else []

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
