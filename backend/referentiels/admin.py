"""Admin des référentiels (H38) : le formulaire arrête l'erreur, la base reste le filet (T37)."""

from django.contrib import admin
from django.db.models import Q

from referentiels.models import Article, Client, Site


class SansSuppression(admin.ModelAdmin):
    """On archive, on ne supprime pas (conventions, T37)."""

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Site)
class SiteAdmin(SansSuppression):
    list_display = ["code", "nom", "nature", "magasin", "archive"]
    list_filter = ["nature", "archive"]
    search_fields = ["code", "nom"]

    def get_readonly_fields(self, request, obj=None):
        # Code et nature sont saisis une fois (B2, T24).
        return ["code", "nature"] if obj else []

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
    list_display = ["code", "nom", "unite", "archive"]
    list_filter = ["archive"]
    search_fields = ["code", "nom"]

    def get_readonly_fields(self, request, obj=None):
        return ["code"] if obj else []


@admin.register(Client)
class ClientAdmin(SansSuppression):
    list_display = ["nom", "telephone", "quartier", "archive"]
    list_filter = ["archive"]
    search_fields = ["nom", "telephone", "quartier"]
