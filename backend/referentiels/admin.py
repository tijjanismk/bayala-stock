"""Admin des référentiels (H38) : le formulaire arrête l'erreur, la base reste le filet (T37)."""

from django import forms
from django.contrib import admin
from django.db.models import Q

from comptes.admin import ReserveAuxSuperutilisateurs
from config.admin_texte import colonne_oui_non
from referentiels.models import Article, Client, Site, Unite
from referentiels.services import juger_reglage, nom_du_premier_depot


class SansSuppression(admin.ModelAdmin):
    """On archive, on ne supprime pas (conventions, T37)."""

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


class SiteCreationForm(forms.ModelForm):
    """Création d'un site dans l'admin (ADR 0023) : un magasin dit s'il vend son propre
    stock et nomme son premier entrepôt, créé avec lui (`SiteAdmin.save_model`)."""

    nom_depot = forms.CharField(
        label="nom de son premier entrepôt",
        max_length=100,
        required=False,
        help_text="Magasin seulement ; vide : « Entrepôt » suivi du nom du magasin.",
    )

    class Meta:
        model = Site
        fields = ["nom", "nature", "magasin", "vend_son_stock", "archive"]

    def clean(self):
        donnees = super().clean()
        nature, nom = donnees.get("nature"), (donnees.get("nom") or "").strip()
        if nature == Site.Nature.MAGASIN:
            if donnees.get("vend_son_stock") is None:
                self.add_error("vend_son_stock", "Dites si ce magasin vend aussi son propre stock.")
            nom_depot = (donnees.get("nom_depot") or "").strip() or nom_du_premier_depot(nom)
            if nom_depot == nom or Site.objects.filter(nom=nom_depot).exists():
                self.add_error("nom_depot", "Ce nom existe déjà.")
            donnees["nom_depot"] = nom_depot
        elif donnees.get("nom_depot"):
            self.add_error("nom_depot", "Seul un magasin nomme son premier entrepôt.")
        return donnees


@admin.register(Site)
class SiteAdmin(SansSuppression):
    list_display = ["code", "nom", "nature", "magasin", "vend_son_stock_en_mots", "archivee"]
    list_filter = ["nature", "archive"]
    archivee = colonne_oui_non("archive", "Archivée")
    search_fields = ["code", "nom"]

    @admin.display(description="Vend son propre stock", ordering="vend_son_stock")
    def vend_son_stock_en_mots(self, site) -> str:
        """En mots (ADR 0021) ; rien pour un entrepôt, qui n'a pas ce réglage."""
        if site.vend_son_stock is None:
            return ""
        return "Oui" if site.vend_son_stock else "Non"

    @staticmethod
    def _reglage_en_lecture(request, obj) -> bool:
        # Le réglage d'un magasin : le superutilisateur seul le change (ADR 0023, C1) ;
        # un entrepôt ne l'a pas.
        return obj is not None and (
            obj.nature == Site.Nature.DEPOT or not request.user.is_superuser
        )

    def get_readonly_fields(self, request, obj=None):
        # Le code est donné par le serveur (ADR 0017) ; la nature est saisie une fois (B2).
        if obj is None:
            return ["code"]
        lecture = ["code", "nature"]
        if self._reglage_en_lecture(request, obj):
            lecture.append("vend_son_stock_en_mots")  # en mots, pas en coche (ADR 0021)
        return lecture

    def get_exclude(self, request, obj=None):
        return ["vend_son_stock"] if self._reglage_en_lecture(request, obj) else []

    def get_form(self, request, obj=None, **kwargs):
        # Parent : un magasin non archivé, ou le magasin actuel du dépôt, même
        # archivé, pour que la fiche reste modifiable.
        if obj is None:
            kwargs["form"] = SiteCreationForm
        form = super().get_form(request, obj, **kwargs)
        if "magasin" not in form.base_fields:  # fiche en lecture seule, sans `change_site`
            return form
        choix = Q(nature=Site.Nature.MAGASIN, archive=False)
        if obj and obj.magasin_id:
            choix |= Q(id=obj.magasin_id)
        form.base_fields["magasin"].queryset = Site.objects.filter(choix)
        return form

    def save_model(self, request, obj, form, change):
        # La vue de l'admin est dans une transaction : le magasin et son premier entrepôt
        # sont écrits ensemble, ou rien (ADR 0023, B1).
        if change and "vend_son_stock" in form.changed_data:
            juger_reglage(request.user, obj, form.initial.get("vend_son_stock"))
        super().save_model(request, obj, form, change)
        if not change and obj.nature == Site.Nature.MAGASIN:
            depot = Site(nom=form.cleaned_data["nom_depot"], nature=Site.Nature.DEPOT, magasin=obj)
            depot.full_clean()
            depot.save()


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
