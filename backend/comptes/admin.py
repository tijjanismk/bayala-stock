"""Admin des comptes et des groupes, réservée aux superutilisateurs (ADR 0002, 0010, H38).

Un compte de l'équipe qui n'est pas superutilisateur n'y entre pas, quels
que soient ses droits Django : sinon `change_utilisateur` lui donnerait la
case « superutilisateur » et toute la liste des droits (T128). Un compte ne
se supprime jamais, même par un superutilisateur : on le désactive.
"""

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html

from comptes.models import SiteAutorise, Utilisateur
from config.admin_texte import colonne_oui_non
from referentiels.models import Site


def est_superutilisateur(request) -> bool:
    return request.user.is_active and request.user.is_superuser


class ReserveAuxSuperutilisateurs:
    """Garde d'admin : tout refusé à qui n'est pas superutilisateur actif (T128).

    Sans droit de voir, l'admin répond 403 sur la liste et la fiche, et ne
    montre pas le module sur la page d'accueil.
    """

    def has_module_permission(self, request):
        return est_superutilisateur(request)

    def has_view_permission(self, request, obj=None):
        return est_superutilisateur(request)

    def has_add_permission(self, request, *args):
        return est_superutilisateur(request)

    def has_change_permission(self, request, obj=None):
        return est_superutilisateur(request)

    def has_delete_permission(self, request, obj=None):
        return est_superutilisateur(request)


class AncienDepotEnLigne(ReserveAuxSuperutilisateurs, admin.TabularInline):
    model = SiteAutorise
    extra = 0
    fields = readonly_fields = ("site",)
    verbose_name_plural = "Anciens rattachements à des entrepôts"

    def get_queryset(self, request):
        return super().get_queryset(request).filter(site__nature=Site.Nature.DEPOT)

    def has_add_permission(self, request, *args):
        return False


class FormulaireMagasins(forms.ModelForm):
    magasins = forms.ModelMultipleChoiceField(
        queryset=Site.objects.filter(nature=Site.Nature.MAGASIN).order_by("code"),
        required=False,
        label="Magasins autorisés",
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["magasins"] = [
                lien.site_id
                for lien in self.instance.rattachements.all()
                if lien.site.nature == Site.Nature.MAGASIN
            ]


class AjouterUtilisateur(FormulaireMagasins, AdminUserCreationForm):
    pass


class ModifierUtilisateur(FormulaireMagasins, UserChangeForm):
    pass


class FiltreRole(admin.RelatedFieldListFilter):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title = "Rôle"


class ChoixDesDroits(forms.CheckboxSelectMultiple):
    template_name = "comptes/widgets/droits.html"


def presenter_les_droits(champ):
    metier, techniques = [], []
    for droit in champ.queryset.select_related("content_type"):
        modele = droit.content_type.model_class()
        if modele and droit.codename in {code for code, _ in modele._meta.permissions}:
            metier.append((droit.pk, droit.name))
        else:
            techniques.append((droit.pk, f"{droit.content_type.name} — {droit.name}"))
    champ.choices = [
        ("Droits métier", sorted(metier, key=lambda choix: choix[1].casefold())),
        ("Autres droits Django", techniques),
    ]
    return champ


@admin.register(Utilisateur)
class UtilisateurAdmin(ReserveAuxSuperutilisateurs, UserAdmin):
    add_form = AjouterUtilisateur
    form = ModifierUtilisateur
    add_form_template = "admin/comptes/utilisateur/add_form.html"
    change_list_template = "admin/comptes/utilisateur/change_list.html"
    list_display = ("identifiant", "nom_complet", "roles", "magasins_autorises", "compte_actif")
    list_display_links = ("identifiant",)
    list_filter = ("is_active", ("groups", FiltreRole))
    filter_horizontal = ()
    compte_actif = colonne_oui_non("is_active", "Actif")

    identite = ("Identité", {"fields": ("username", ("first_name", "last_name"), "email")})
    acces = ("Accès", {"fields": ("groups", "magasins")})
    add_fieldsets = (
        identite,
        acces,
        ("Mot de passe", {"fields": ("usable_password", "password1", "password2")}),
    )
    fieldsets = (
        identite,
        acces,
        ("Connexion", {"fields": ("is_active", "password")}),
        (
            "Accès avancé",
            {
                "classes": ("collapse",),
                "fields": ("is_staff", "is_superuser", "user_permissions"),
                "description": "La correction du stock et l’antidatage sont réservés "
                "aux superutilisateurs.",
            },
        ),
        (
            "Historique du compte",
            {"classes": ("collapse",), "fields": ("last_login", "date_joined")},
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("groups", "rattachements__site")

    @admin.display(description="Identifiant", ordering="username")
    def identifiant(self, objet):
        return objet.get_username()

    @admin.display(description="Nom", ordering="last_name")
    def nom_complet(self, objet):
        return objet.get_full_name() or self.get_empty_value_display()

    @admin.display(description="Rôles")
    def roles(self, objet):
        noms = sorted(groupe.name for groupe in objet.groups.all())
        if objet.is_superuser:
            noms.insert(0, "Superutilisateur")
        return ", ".join(noms) or self.get_empty_value_display()

    @admin.display(description="Magasins autorisés")
    def magasins_autorises(self, objet):
        codes = sorted(
            lien.site.code
            for lien in objet.rattachements.all()
            if lien.site.nature == Site.Nature.MAGASIN
        )
        return ", ".join(codes) or self.get_empty_value_display()

    def get_inlines(self, request, obj=None):
        if obj and any(lien.site.nature == Site.Nature.DEPOT for lien in obj.rattachements.all()):
            return [AncienDepotEnLigne]
        return []

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        liens = SiteAutorise.objects.filter(
            utilisateur=form.instance, site__nature=Site.Nature.MAGASIN
        )
        anciens = set(liens.values_list("site_id", flat=True))
        choisis = {site.pk for site in form.cleaned_data["magasins"]}
        if retires := anciens - choisis:
            liens.filter(site_id__in=retires).delete()
        SiteAutorise.objects.bulk_create(
            SiteAutorise(utilisateur=form.instance, site_id=pk) for pk in sorted(choisis - anciens)
        )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "username":
            kwargs["label"] = "Identifiant"
        if db_field.name == "is_active":
            kwargs.update(label="Compte actif", help_text="Décochez pour désactiver ce compte.")
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "groups":
            kwargs.update(
                label="Rôles attribués",
                help_text="Cochez les rôles à attribuer à ce compte.",
                widget=forms.CheckboxSelectMultiple,
            )
        if db_field.name == "user_permissions":
            kwargs.update(
                label="Droits individuels",
                help_text="À utiliser pour les exceptions aux rôles attribués.",
                widget=ChoixDesDroits,
            )
            return presenter_les_droits(
                super().formfield_for_manytomany(db_field, request, **kwargs)
            )
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def has_delete_permission(self, request, obj=None):
        # Un compte se désactive, il ne se supprime pas (ADR 0010) : ni bouton,
        # ni action « supprimer la sélection », ni page de suppression (403).
        return False


admin.site.unregister(Group)


@admin.register(Group)
class GroupeAdmin(ReserveAuxSuperutilisateurs, GroupAdmin):
    list_display = ("nom_du_role", "membres")
    fields = ("name", "permissions")
    filter_horizontal = ()

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {**(extra_context or {}), "title": "Rôles"})

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(nombre_membres=Count("user"))

    @admin.display(description="Rôle", ordering="name")
    def nom_du_role(self, objet):
        return objet.name

    @admin.display(description="Membres", ordering="nombre_membres")
    def membres(self, objet):
        lien = reverse(
            "admin:comptes_utilisateur_changelist", query={"groups__id__exact": objet.pk}
        )
        return format_html(
            '<a href="{}" aria-label="Utilisateurs du rôle {}">{}</a>',
            lien,
            objet.name,
            objet.nombre_membres,
        )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "name":
            kwargs["label"] = "Nom du rôle"
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "permissions":
            kwargs.update(label="Droits du rôle", help_text="", widget=ChoixDesDroits)
            return presenter_les_droits(
                super().formfield_for_manytomany(db_field, request, **kwargs)
            )
        return super().formfield_for_manytomany(db_field, request, **kwargs)
