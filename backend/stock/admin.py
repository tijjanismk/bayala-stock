"""Admin du stock : lecture seule, pour tout le monde, superutilisateur compris (T26).

Rien ne s'écrit ici : les opérations passent par le service de M-3 et le
solde est tenu par la base (ADR 0003, 0004).
"""

from django.contrib import admin

from stock.models import Mouvement, Operation, Reception, Solde, Transfert


class LectureSeule(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


class MouvementEnLigne(admin.TabularInline):
    model = Mouvement
    fields = ["site", "article", "quantite", "en_transit"]
    readonly_fields = fields
    extra = 0
    can_delete = False

    def get_queryset(self, request):
        # Sans jointure, chaque ligne lit son site et son article : 2 requêtes par mouvement.
        return super().get_queryset(request).select_related("site", "article")

    def has_add_permission(self, request, obj=None) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Operation)
class OperationAdmin(LectureSeule):
    list_display = ["id", "nature", "site", "auteur", "date_reelle", "date_saisie"]
    list_filter = ["nature", "site"]
    list_select_related = ["site", "auteur"]
    date_hierarchy = "date_reelle"
    inlines = [MouvementEnLigne]


@admin.register(Mouvement)
class MouvementAdmin(LectureSeule):
    list_display = ["id", "operation", "site", "article", "quantite", "en_transit", "date_reelle"]
    list_filter = ["en_transit", "site"]
    list_select_related = ["operation", "site", "article"]
    search_fields = ["article__code", "article__nom"]


@admin.register(Solde)
class SoldeAdmin(LectureSeule):
    list_display = ["site", "article", "quantite"]
    list_filter = ["site"]
    list_select_related = ["site", "article"]
    search_fields = ["article__code", "article__nom"]


@admin.register(Transfert)
class TransfertAdmin(LectureSeule):
    list_display = ["operation", "site_destination"]
    list_filter = ["site_destination"]
    list_select_related = ["operation", "site_destination"]


@admin.register(Reception)
class ReceptionAdmin(LectureSeule):
    list_display = ["operation", "transfert"]
    list_select_related = ["operation", "transfert"]
