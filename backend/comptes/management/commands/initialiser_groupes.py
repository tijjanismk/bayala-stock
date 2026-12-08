"""Crée les trois groupes et leur donne les droits proposés (S-5, S-7, T65, T66).

La proposition suit la table « Droits par geste » de `docs/schema-donnees.md`,
limitée aux droits déjà déclarés dans les modèles : chaque tâche qui déclare
un droit l'ajoute ici. La commande ajoute ce qui manque et ne retire que les
droits de `RETIRES` : le superutilisateur ajuste les groupes dans l'admin (T65).
Elle écrit ce qu'elle retire et ce qui dépasse la proposition. Lancée deux
fois, elle donne le même résultat.
Les groupes sont repérés par leur nom : un groupe renommé dans l'admin est
recréé sous son nom d'origine au passage suivant. Un groupe proposé que la
commande a renommé (`ANCIENS_NOMS`, S-13) passe d'abord à son nouveau nom :
la même ligne en base, donc mêmes membres et mêmes droits ; si les deux noms
existent, les membres et les droits de l'ancien passent au nouveau, puis
l'ancien est supprimé. Le journal d'audit le suit par ses déclencheurs.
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
        "stock.envoyer_transfert",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
    ],
    "Gestionnaire d'entrepôt": [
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
        "referentiels.gerer_articles",
        "referentiels.gerer_clients",
        "referentiels.importer_referentiels",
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

# Droits déclarés qu'aucun groupe proposé ne reçoit : ils restent aux superutilisateurs
# (ADR 0010), qui peuvent les donner dans l'admin. Le porteur peut donner `gerer_sites`
# au chef plus tard (T131).
HORS_GROUPES: dict[str, str] = {
    "comptes.acces_tous_sites": "ancien droit, accès global réservé au superutilisateur (ADR 0032)",
    "comptes.voir_stock_tous_sites": "ancien droit, lecture globale réservée au superutilisateur",
    "referentiels.gerer_sites": "créer et archiver un site : superutilisateurs seuls (ADR 0010)",
    "referentiels.gerer_societe": "modifier la fiche de la société : superutilisateurs seuls "
    "(ADR 0029)",
    "stock.antidater": "dater la veille ou l'avant-veille : date du jour (H35, 2026-12-03)",
    "stock.antidater_long": "dater jusqu'à sept jours : date du jour (H35, 2026-12-03)",
}

# Les groupes proposés relevaient d'anciens réglages d'antidatage et d'accès global.
RETIRES: tuple[str, ...] = (
    "stock.antidater",
    "stock.antidater_long",
    "comptes.acces_tous_sites",
    "comptes.voir_stock_tous_sites",
)

# Ancien nom d'un groupe proposé, vers son nom d'aujourd'hui : le groupe déjà créé est
# renommé, jamais recréé à côté (S-13 ; le mot montré est « entrepôt », ADR 0023).
ANCIENS_NOMS: dict[str, str] = {
    "Gestionnaire de dépôt": "Gestionnaire d'entrepôt",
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
    help = (
        "Renomme les groupes d'ANCIENS_NOMS, crée les groupes, ajoute les droits proposés "
        "et retire ceux de RETIRES."
    )

    def renommer(self, ancien_nom: str, nouveau_nom: str) -> None:
        ancien = Group.objects.filter(name=ancien_nom).first()
        if ancien is None:
            return
        nouveau = Group.objects.filter(name=nouveau_nom).first()
        if nouveau is None:
            ancien.name = nouveau_nom
            ancien.save(update_fields=["name"])
            self.stdout.write(f"renommé : « {ancien_nom} » devient « {nouveau_nom} »")
            return
        membres = list(ancien.user_set.all())
        nouveau.user_set.add(*membres)
        nouveau.permissions.add(*ancien.permissions.all())
        ancien.delete()
        self.stdout.write(
            f"réuni : les {len(membres)} membres et les droits de « {ancien_nom} » passent "
            f"à « {nouveau_nom} », puis « {ancien_nom} » est supprimé"
        )

    @transaction.atomic
    def handle(self, *args, **options):
        for ancien_nom, nouveau_nom in ANCIENS_NOMS.items():
            self.renommer(ancien_nom, nouveau_nom)
        a_retirer = {trouver(nom) for nom in RETIRES}
        for nom_groupe, noms in PROPOSITION.items():
            proposes = [trouver(nom) for nom in noms]
            groupe, cree = Group.objects.get_or_create(name=nom_groupe)
            deja = set(groupe.permissions.all())
            manquants = [d for d in proposes if d not in deja]
            retires = deja & a_retirer
            groupe.permissions.add(*manquants)
            groupe.permissions.remove(*retires)
            en_plus = sorted(nom_du_droit(d) for d in deja - set(proposes) - retires)

            self.stdout.write(f"{nom_groupe} : {'créé' if cree else 'déjà là'}")
            for droit in sorted(nom_du_droit(d) for d in manquants):
                self.stdout.write(f"  ajouté : {droit}")
            for droit in sorted(nom_du_droit(d) for d in retires):
                self.stdout.write(f"  retiré : {droit}")
            for droit in en_plus:
                self.stdout.write(f"  en plus de la proposition, gardé : {droit}")
