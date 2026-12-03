"""Commande `initialiser_groupes` : S-5, S-7, S-12 (H35 du 2026-12-03), S-13 (ADR 0023).

T65, T66, T131, ADR 0010.
"""

from io import StringIO

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import CommandError

from audit.models import JournalAudit
from comptes.management.commands import initialiser_groupes as commande

pytestmark = pytest.mark.django_db

ATTENDU = {
    "Gestionnaire de magasin": {
        "commandes.livrer",
        "commandes.recevoir_retour",
        "commandes.saisir_commande",
        "referentiels.gerer_clients",
        "stock.envoyer_transfert",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
    },
    "Gestionnaire d'entrepôt": {
        "stock.envoyer_transfert",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
    },
    "Chef": {
        "audit.voir_journal_audit",
        "commandes.annuler_non_livre",
        "commandes.livrer",
        "commandes.recevoir_retour",
        "commandes.saisir_commande",
        "comptes.acces_tous_sites",
        "comptes.voir_stock_tous_sites",
        "referentiels.gerer_articles",
        "referentiels.gerer_clients",
        "referentiels.importer_referentiels",
        "stock.corriger_stock",
        "stock.envoyer_transfert",
        "stock.importer_stock_initial",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
        "stock.valider_deplacement",
        "stock.saisir_inventaire",  # ADR 0025, T840
        "stock.valider_inventaire",
    },
}


def lancer() -> str:
    sortie = StringIO()
    call_command("initialiser_groupes", stdout=sortie)
    return sortie.getvalue()


def etat() -> dict[str, set[str]]:
    return {
        g.name: {f"{p.content_type.app_label}.{p.codename}" for p in g.permissions.all()}
        for g in Group.objects.prefetch_related("permissions__content_type")
    }


def droit(nom: str) -> Permission:
    app_label, _, codename = nom.partition(".")
    return Permission.objects.get(content_type__app_label=app_label, codename=codename)


def test_les_trois_groupes_recoivent_exactement_les_droits_declares():
    lancer()

    assert etat() == ATTENDU


def test_lancee_deux_fois_la_commande_donne_le_meme_resultat():
    lancer()
    premier = etat()
    lancer()

    assert etat() == premier == ATTENDU
    assert Group.objects.count() == 3


def test_un_droit_retire_a_la_main_revient():
    lancer()
    Group.objects.get(name="Chef").permissions.remove(droit("comptes.acces_tous_sites"))

    sortie = lancer()

    assert etat() == ATTENDU
    assert "ajouté : comptes.acces_tous_sites" in sortie


def test_un_droit_ajoute_a_la_main_reste_et_est_signale():
    lancer()
    Group.objects.get(name="Gestionnaire d'entrepôt").permissions.add(
        droit("referentiels.gerer_clients")
    )

    sortie = lancer()

    assert etat()["Gestionnaire d'entrepôt"] == ATTENDU["Gestionnaire d'entrepôt"] | {
        "referentiels.gerer_clients"
    }
    assert "en plus de la proposition, gardé : referentiels.gerer_clients" in sortie


def test_aucun_droit_sur_les_comptes_ni_droit_par_defaut_de_django():
    lancer()

    for droits in etat().values():
        for nom in droits:
            codename = nom.partition(".")[2]
            assert not codename.startswith(("add_", "change_", "delete_", "view_")), nom


def test_tout_droit_declare_dans_un_modele_est_dans_la_proposition():
    # Un droit nouveau s'ajoute à la commande avec sa tâche (taches.md).
    proposes = {nom for noms in commande.PROPOSITION.values() for nom in noms}
    declares = {
        f"{p.content_type.app_label}.{p.codename}"
        for p in Permission.objects.select_related("content_type")
        if not p.codename.startswith(("add_", "change_", "delete_", "view_"))
    }

    assert declares == proposes | set(commande.HORS_GROUPES)
    assert not proposes & set(commande.HORS_GROUPES)


def test_trois_groupes_sans_administrateur_et_annuler_au_chef_seul():
    lancer()

    assert set(etat()) == {"Gestionnaire de magasin", "Gestionnaire d'entrepôt", "Chef"}
    avec_annulation = {
        nom for nom, droits in etat().items() if "commandes.annuler_non_livre" in droits
    }
    assert avec_annulation == {"Chef"}


def test_un_groupe_administrateur_deja_cree_n_est_ni_retire_ni_modifie():
    ancien = Group.objects.create(name="Administrateur")
    ancien.permissions.add(droit("referentiels.gerer_sites"))

    lancer()

    assert etat()["Administrateur"] == {"referentiels.gerer_sites"}
    assert {nom: d for nom, d in etat().items() if nom != "Administrateur"} == ATTENDU


ANTIDATAGE = {"stock.antidater", "stock.antidater_long"}


def test_aucun_groupe_propose_ne_recoit_un_droit_d_antidatage():
    lancer()

    assert all(not droits & ANTIDATAGE for droits in etat().values())
    assert set(commande.RETIRES) == ANTIDATAGE
    assert set(commande.RETIRES) <= set(commande.HORS_GROUPES)


def test_relancee_sur_des_groupes_qui_antidataient_la_commande_leur_retire_ces_droits_seuls(
    django_user_model,
):
    # Groupes créés avant la révision de H35 du 2026-12-03 : les deux droits y sont.
    lancer()
    for nom, droits in {
        "Gestionnaire de magasin": ["stock.antidater"],
        "Gestionnaire d'entrepôt": ["stock.antidater"],
        "Chef": ["stock.antidater", "stock.antidater_long"],
    }.items():
        Group.objects.get(name=nom).permissions.add(*(droit(d) for d in droits))
    Group.objects.get(name="Chef").permissions.add(droit("referentiels.gerer_sites"))
    # Donnés ailleurs que dans un groupe proposé : la commande n'y touche pas.
    autre = Group.objects.create(name="Saisie en retard")
    autre.permissions.add(droit("stock.antidater"))
    awa = django_user_model.objects.create_user("awa", password="essai-local")
    awa.user_permissions.add(droit("stock.antidater_long"))
    avant = JournalAudit.objects.filter(table_suivie="auth_group_permissions").count()

    sortie = lancer()

    proposes = {nom: d for nom, d in etat().items() if nom in ATTENDU}
    assert proposes == ATTENDU | {"Chef": ATTENDU["Chef"] | {"referentiels.gerer_sites"}}
    assert "retiré : stock.antidater" in sortie
    assert "retiré : stock.antidater_long" in sortie
    assert "en plus de la proposition, gardé : referentiels.gerer_sites" in sortie
    assert "gardé : stock.antidater" not in sortie
    assert etat()["Saisie en retard"] == {"stock.antidater"}
    assert django_user_model.objects.get(pk=awa.pk).has_perm("stock.antidater_long")
    retraits = JournalAudit.objects.filter(table_suivie="auth_group_permissions").order_by("id")[
        avant:
    ]
    assert [ligne.action for ligne in retraits] == [JournalAudit.Action.SUPPRESSION] * 4

    assert "retiré" not in lancer()  # le second passage n'a plus rien à retirer


def test_un_droit_introuvable_fait_echouer_la_commande_sans_rien_ecrire(monkeypatch):
    monkeypatch.setattr(
        commande,
        "PROPOSITION",
        {"Chef": ["comptes.acces_tous_sites"], "Fantôme": ["stock.droit_inexistant"]},
    )

    with pytest.raises(CommandError, match="stock.droit_inexistant"):
        lancer()
    assert not Group.objects.exists()


# S-13 : « Gestionnaire de dépôt » devient « Gestionnaire d'entrepôt » (ADR 0023).
ANCIEN = "Gestionnaire de dépôt"
NOUVEAU = "Gestionnaire d'entrepôt"


def membres(nom_groupe: str) -> set[str]:
    return set(Group.objects.get(name=nom_groupe).user_set.values_list("username", flat=True))


def journal_du_groupe(pk: int, avant: int) -> list[JournalAudit]:
    lignes = JournalAudit.objects.filter(table_suivie="auth_group", objet_id=pk).order_by("id")
    return list(lignes[avant:])


def test_le_groupe_de_l_ancien_nom_est_renomme_avec_ses_membres_et_ses_droits(
    django_user_model,
):
    # Le groupe laissé par la commande d'avant : droits proposés, antidatage d'avant la
    # révision de H35, un droit ajouté à la main, deux membres.
    ancien = Group.objects.create(name=ANCIEN)
    ancien.permissions.add(
        *(droit(d) for d in ATTENDU[NOUVEAU] | {"stock.antidater", "referentiels.gerer_clients"})
    )
    for identifiant in ("dia", "sidi"):
        django_user_model.objects.create_user(identifiant, password="essai-local").groups.add(
            ancien
        )
    avant = JournalAudit.objects.filter(table_suivie="auth_group", objet_id=ancien.pk).count()

    sortie = lancer()

    assert Group.objects.get(name=NOUVEAU).pk == ancien.pk
    assert set(etat()) == set(ATTENDU)
    assert membres(NOUVEAU) == {"dia", "sidi"}
    assert etat()[NOUVEAU] == ATTENDU[NOUVEAU] | {"referentiels.gerer_clients"}
    assert f"renommé : « {ANCIEN} » devient « {NOUVEAU} »" in sortie
    assert "retiré : stock.antidater" in sortie
    journal = journal_du_groupe(ancien.pk, avant)
    assert [ligne.action for ligne in journal] == [JournalAudit.Action.MODIFICATION]
    assert (journal[0].avant["name"], journal[0].apres["name"]) == (ANCIEN, NOUVEAU)


def test_sur_une_base_neuve_le_groupe_est_cree_sous_le_nouveau_nom():
    sortie = lancer()

    assert f"{NOUVEAU} : créé" in sortie
    assert not Group.objects.filter(name=ANCIEN).exists()
    assert "renommé" not in sortie
    assert "réuni" not in sortie


def test_les_deux_noms_presents_l_ancien_est_reuni_au_nouveau_sans_perdre_de_membre(
    django_user_model,
):
    lancer()
    nouveau = Group.objects.get(name=NOUVEAU)
    ancien = Group.objects.create(name=ANCIEN)
    ancien.permissions.add(
        droit("stock.saisir_entree"), droit("referentiels.gerer_clients"), droit("stock.antidater")
    )
    dia, sidi, fanta = (
        django_user_model.objects.create_user(identifiant, password="essai-local")
        for identifiant in ("dia", "sidi", "fanta")
    )
    dia.groups.add(ancien, nouveau)
    sidi.groups.add(ancien)
    fanta.groups.add(nouveau)
    avant = JournalAudit.objects.filter(table_suivie="auth_group", objet_id=ancien.pk).count()

    sortie = lancer()

    assert not Group.objects.filter(pk=ancien.pk).exists()
    assert Group.objects.get(name=NOUVEAU).pk == nouveau.pk
    assert set(etat()) == set(ATTENDU)
    assert membres(NOUVEAU) == {"dia", "sidi", "fanta"}
    assert etat()[NOUVEAU] == ATTENDU[NOUVEAU] | {"referentiels.gerer_clients"}
    assert f"réuni : les 2 membres et les droits de « {ANCIEN} » passent à « {NOUVEAU} »" in sortie
    assert "retiré : stock.antidater" in sortie
    journal = journal_du_groupe(ancien.pk, avant)
    assert [ligne.action for ligne in journal] == [JournalAudit.Action.SUPPRESSION]


def test_lancee_deux_fois_apres_le_renommage_la_commande_donne_le_meme_resultat(
    django_user_model,
):
    ancien = Group.objects.create(name=ANCIEN)
    django_user_model.objects.create_user("dia", password="essai-local").groups.add(ancien)
    lancer()
    premier = etat()

    sortie = lancer()

    assert etat() == premier == ATTENDU
    assert membres(NOUVEAU) == {"dia"}
    assert Group.objects.count() == 3
    assert "renommé" not in sortie
    assert "réuni" not in sortie


def test_les_noms_proposes_ne_disent_pas_depot_et_chaque_ancien_nom_mene_a_un_groupe_propose():
    assert not [nom for nom in commande.PROPOSITION if "dépôt" in nom.lower()]
    assert set(commande.ANCIENS_NOMS.values()) <= set(commande.PROPOSITION)
    assert not set(commande.ANCIENS_NOMS) & set(commande.PROPOSITION)
