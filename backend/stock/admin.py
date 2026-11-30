"""Admin du stock : réservée aux superutilisateurs actifs (ADR 0010, M-12), et en
lecture seule, superutilisateur compris (T26).

Un compte de l'équipe qui a le droit « voir » n'y entre pas : elle montre tous les
sites, auteur et motif compris, sans le filtre du périmètre (ADR 0002). Rien ne
s'écrit ici : les opérations passent par le service de M-3 et le solde est tenu
par la base (ADR 0003, 0004).
"""

from django.contrib import admin

from comptes.admin import ReserveAuxSuperutilisateurs
from config.admin_texte import colonne_oui_non
from stock.models import Mouvement, Operation, Reception, Solde, Transfert


class LectureSeule(ReserveAuxSuperutilisateurs, admin.ModelAdmin):
    """Voir : superutilisateur seul (garde héritée) ; ajouter, modifier, supprimer : personne."""

    def has_add_permission(self, request, obj=None) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


class MouvementEnLigne(admin.TabularInline):
    model = Mouvement
    fields = ["site", "article", "quantite", "en_transit_en_mots"]
    readonly_fields = fields
    en_transit_en_mots = colonne_oui_non("en_transit", "En transit")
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
    readonly_fields = [
        "remplace",
        "annule",
    ]  # ADR 0020 : liens non modifiables, donc cachés du formulaire
    list_filter = ["nature", "site"]
    list_select_related = ["site", "auteur"]
    date_hierarchy = "date_reelle"
    inlines = [MouvementEnLigne]


@admin.register(Mouvement)
class MouvementAdmin(LectureSeule):
    list_display = [
        "id",
        "operation",
        "site",
        "article",
        "quantite",
        "en_transit_en_mots",
        "date_reelle",
    ]
    # La fiche, en lecture seule, dessinerait elle aussi la coche : le champ y est dit en mots.
    fields = ["operation", "site", "article", "quantite", "en_transit_en_mots", "date_reelle"]
    readonly_fields = ["en_transit_en_mots"]
    en_transit_en_mots = colonne_oui_non("en_transit", "En transit")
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
