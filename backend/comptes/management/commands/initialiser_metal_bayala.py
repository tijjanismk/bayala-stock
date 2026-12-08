"""Initialisation des données de Métal Bayala, lancée explicitement sur le poste client."""

import json
from getpass import GetPassWarning, getpass
from pathlib import Path
from warnings import catch_warnings, simplefilter

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from comptes.models import Utilisateur
from referentiels.models import Site
from referentiels.services import creer_magasin

IDENTIFIANT = "francise"
FICHIER_CLIENT = Path(__file__).with_name("metal_bayala.json")


def demander_mot_de_passe() -> str:
    try:
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            mot_de_passe = getpass(f"Mot de passe initial de {IDENTIFIANT} : ")
            confirmation = getpass("Confirmer le mot de passe : ")
    except GetPassWarning:
        raise CommandError("Lancez la commande dans un terminal interactif.") from None
    except EOFError, KeyboardInterrupt:
        raise CommandError("La saisie du mot de passe a été interrompue.") from None
    if mot_de_passe != confirmation:
        raise CommandError("Les deux mots de passe diffèrent.")
    validate_password(mot_de_passe, user=Utilisateur(username=IDENTIFIANT))
    return mot_de_passe


def verifier_site(site: Site, *, magasin: Site | None) -> None:
    nature = Site.Nature.MAGASIN if magasin is None else Site.Nature.DEPOT
    rattachement = None if magasin is None else magasin.pk
    vend_son_stock = False if magasin is None else None
    if (
        site.nature != nature
        or site.magasin_id != rattachement
        or site.vend_son_stock is not vend_son_stock
        or site.archive
    ):
        raise CommandError(f"Le site « {site.nom} » existe avec une configuration différente.")


class Command(BaseCommand):
    help = "Crée les magasins, les entrepôts et le superutilisateur de Métal Bayala."
    requires_migrations_checks = True

    def handle(self, *args, **options):
        try:
            magasins = json.loads(FICHIER_CLIENT.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as erreur:
            raise CommandError(
                f"La configuration client {FICHIER_CLIENT.name} ne peut pas être lue."
            ) from erreur

        try:
            compte_existant = Utilisateur.objects.filter(username__iexact=IDENTIFIANT).exists()
            mot_de_passe = None if compte_existant else demander_mot_de_passe()
            with transaction.atomic():
                compte = (
                    Utilisateur.objects.select_for_update()
                    .filter(username__iexact=IDENTIFIANT)
                    .first()
                )
                compte_cree = compte is None
                if compte is None:
                    if mot_de_passe is None:
                        raise CommandError("Relancez la commande pour initialiser le compte.")
                    compte = Utilisateur.objects.create_superuser(
                        username=IDENTIFIANT, password=mot_de_passe
                    )
                elif not (
                    compte.is_active
                    and compte.is_staff
                    and compte.is_superuser
                    and compte.has_usable_password()
                ):
                    raise CommandError(f"Le compte « {IDENTIFIANT} » existe avec un autre statut.")

                for nom, entrepots in magasins.items():
                    magasin = Site.objects.select_for_update().filter(nom=nom).first()
                    if magasin is None:
                        magasin, _ = creer_magasin(
                            compte, nom=nom, vend_son_stock=False, nom_depot=entrepots[0]
                        )
                    else:
                        verifier_site(magasin, magasin=None)
                    for nom_entrepot in entrepots:
                        entrepot = Site.objects.select_for_update().filter(nom=nom_entrepot).first()
                        if entrepot is None:
                            entrepot = Site(
                                nom=nom_entrepot, nature=Site.Nature.DEPOT, magasin=magasin
                            )
                            entrepot.full_clean()
                            entrepot.save()
                        else:
                            verifier_site(entrepot, magasin=magasin)
        except ValidationError as erreur:
            raise CommandError("\n".join(erreur.messages)) from erreur

        etat = "créé" if compte_cree else "déjà en place"
        nombre_entrepots = sum(len(entrepots) for entrepots in magasins.values())
        self.stdout.write(
            self.style.SUCCESS(
                f"Métal Bayala initialisé : {len(magasins)} magasins, "
                f"{nombre_entrepots} entrepôts, compte {IDENTIFIANT} {etat}."
            )
        )
