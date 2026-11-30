"""Admin des comptes et des groupes, réservée aux superutilisateurs (ADR 0002, 0010, H38).

Un compte de l'équipe qui n'est pas superutilisateur n'y entre pas, quels
que soient ses droits Django : sinon `change_utilisateur` lui donnerait la
case « superutilisateur » et toute la liste des droits (T128). Un compte ne
se supprime jamais, même par un superutilisateur : on le désactive.
"""

from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group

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


@admin.register(Utilisateur)
class UtilisateurAdmin(ReserveAuxSuperutilisateurs, UserAdmin):
    inlines = [SiteAutoriseEnLigne]
    # La colonne « statut équipe » de Django serait une coche ou une croix (ADR 0021).
    list_display = ("username", "email", "first_name", "last_name", "statut_equipe")
    statut_equipe = colonne_oui_non("is_staff", "Statut équipe")

    def has_delete_permission(self, request, obj=None):
        # Un compte se désactive, il ne se supprime pas (ADR 0010) : ni bouton,
        # ni action « supprimer la sélection », ni page de suppression (403).
        return False


admin.site.unregister(Group)


@admin.register(Group)
class GroupeAdmin(ReserveAuxSuperutilisateurs, GroupAdmin):
    pass
