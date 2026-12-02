"""Crée les trois groupes et leur donne les droits proposés (S-5, S-7, T65, T66).

La proposition suit la table « Droits par geste » de `docs/schema-donnees.md`,
limitée aux droits déjà déclarés dans les modèles : chaque tâche qui déclare
un droit l'ajoute ici. La commande ajoute ce qui manque et ne retire rien :
le superutilisateur ajuste les groupes dans l'admin (T65). Elle écrit ce qui
dépasse la proposition. Lancée deux fois, elle donne le même résultat.
Les groupes sont repérés par leur nom : un groupe renommé dans l'admin est
recréé sous son nom d'origine au passage suivant.
Pas de groupe Administrateur : l'administrateur est un superutilisateur
(ADR 0010). Un groupe Administrateur créé avant S-7 n'est ni retiré ni
modifié : il se retire à la main dans l'admin. Aucun droit sur les comptes
(Utilisateur, Group, SiteAutorise) : ils sont aux seuls superutilisateurs.
"""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

PROPOSITION: dict[str, list[str]] = {
    "Gestionnaire de magasin": [
        "commandes.livrer",
        "commandes.recevoir_retour",
        "commandes.saisir_commande",
        "referentiels.gerer_clients",
        "stock.antidater",
        "stock.envoyer_transfert",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
    ],
    "Gestionnaire de dépôt": [
        "stock.antidater",
        "stock.envoyer_transfert",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
    ],
    "Chef": [
        "audit.voir_journal_audit",
        "commandes.annuler_non_livre",  # au chef seul (H59)
        "commandes.livrer",
        "commandes.recevoir_retour",
        "commandes.saisir_commande",
        "comptes.acces_tous_sites",
        "comptes.voir_stock_tous_sites",  # « compris dans tous les sites » (T66)
        "referentiels.gerer_articles",
        "referentiels.gerer_clients",
        "referentiels.importer_referentiels",
        "stock.antidater",
        "stock.antidater_long",
        "stock.corriger_stock",
        "stock.envoyer_transfert",
        "stock.importer_stock_initial",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
        "stock.valider_deplacement",  # ADR 0024, M-23
        "stock.saisir_inventaire",  # ADR 0025, M-24, T840
        "stock.valider_inventaire",
    ],
}

# Droits déclarés qu'aucun groupe ne reçoit : ils restent aux superutilisateurs
# (ADR 0010). Le porteur peut donner `gerer_sites` au chef plus tard (T131).
HORS_GROUPES: dict[str, str] = {
    "referentiels.gerer_sites": "créer et archiver un site : superutilisateurs seuls (ADR 0010)",
}


def nom_du_droit(droit: Permission) -> str:
    return f"{droit.content_type.app_label}.{droit.codename}"


def trouver(nom: str) -> Permission:
    app_label, _, codename = nom.partition(".")
    droits = list(Permission.objects.filter(content_type__app_label=app_label, codename=codename))
    if len(droits) != 1:
        raise CommandError(
            f"Droit « {nom} » introuvable ou ambigu : lancer « migrate », "
            "ou corriger la proposition."
        )
    return droits[0]


class Command(BaseCommand):
    help = "Crée les groupes et ajoute les droits proposés, sans en retirer."

    @transaction.atomic
    def handle(self, *args, **options):
        for nom_groupe, noms in PROPOSITION.items():
            proposes = [trouver(nom) for nom in noms]
            groupe, cree = Group.objects.get_or_create(name=nom_groupe)
            deja = set(groupe.permissions.all())
            manquants = [d for d in proposes if d not in deja]
            groupe.permissions.add(*manquants)
            en_plus = sorted(nom_du_droit(d) for d in deja - set(proposes))

            self.stdout.write(f"{nom_groupe} : {'créé' if cree else 'déjà là'}")
            for droit in sorted(nom_du_droit(d) for d in manquants):
                self.stdout.write(f"  ajouté : {droit}")
            for droit in en_plus:
                self.stdout.write(f"  en plus de la proposition, gardé : {droit}")
