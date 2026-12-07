"""Admin des comptes et des groupes, réservée aux superutilisateurs (ADR 0002, 0010, H38).

Un compte de l'équipe qui n'est pas superutilisateur n'y entre pas, quels
que soient ses droits Django : sinon `change_utilisateur` lui donnerait la
case « superutilisateur » et toute la liste des droits (T128). Un compte ne
se supprime jamais, même par un superutilisateur : on le désactive.
"""

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html

from comptes.models import SiteAutorise, Utilisateur
from config.admin_texte import colonne_oui_non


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


class SiteAutoriseEnLigne(ReserveAuxSuperutilisateurs, admin.TabularInline):
    # Tous les sites sont proposés, archivés compris : rester rattaché à un
    # site archivé garde la lecture de son historique (T51). Retirer un
    # rattachement reste permis : il ne supprime pas le compte.
    model = SiteAutorise
    extra = 0
    verbose_name = "site autorisé"
    verbose_name_plural = "sites autorisés"

    def get_extra(self, request, obj=None, **kwargs):
        # À la création, le premier site se choisit sans ajouter de ligne.
        return 1 if obj is None else 0


class FiltreRole(admin.RelatedFieldListFilter):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.title = "Rôle"


@admin.register(Utilisateur)
class UtilisateurAdmin(ReserveAuxSuperutilisateurs, UserAdmin):
    inlines = [SiteAutoriseEnLigne]
    add_form_template = "admin/comptes/utilisateur/add_form.html"
    change_list_template = "admin/comptes/utilisateur/change_list.html"
    list_display = ("identifiant", "nom_complet", "roles", "sites_rattaches", "compte_actif")
    list_display_links = ("identifiant",)
    list_filter = ("is_active", ("groups", FiltreRole))
    filter_horizontal = ("user_permissions",)
    compte_actif = colonne_oui_non("is_active", "Actif")

    identite = ("Identité", {"fields": ("username", ("first_name", "last_name"), "email")})
    choix_des_roles = ("Rôles", {"fields": ("groups",)})
    add_fieldsets = (
        identite,
        choix_des_roles,
        ("Mot de passe", {"fields": ("usable_password", "password1", "password2")}),
    )
    fieldsets = (
        identite,
        choix_des_roles,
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

    @admin.display(description="Sites rattachés")
    def sites_rattaches(self, objet):
        codes = sorted(rattachement.site.code for rattachement in objet.rattachements.all())
        return ", ".join(codes) or self.get_empty_value_display()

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
