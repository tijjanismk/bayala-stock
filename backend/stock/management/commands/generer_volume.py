"""Remplit une base de développement ou de mesure de mouvements réalistes (M-11, D-5).

Jamais sur une vraie base : `--base` doit nommer la base connectée, et la base ne
doit contenir aucune opération. Tout passe par le service de M-3
(`enregistrer_operation`), les huit natures jouées directement, lignes en transit
comprises ; `maintenant` vaut la date réelle simulée, sinon l'antidatage borné à
sept jours (H35) refuserait l'historique. La commande tient son propre stock et
son transit : aucun retrait n'est refusé, aucun transit ne passe sous zéro (le
service ne le contrôle pas).

Forme du volume : quelques articles très demandés et une longue traîne (poids
1 / rang), des livraisons sur les magasins, des entrées surtout sur les dépôts,
des envois des dépôts vers leur magasin, reçus le lendemain, parfois avec écart.
"""

import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from comptes.models import Utilisateur
from metier.dates import FUSEAU, jour_a_bamako
from referentiels.models import Article, Site
from stock.models import Mouvement, Nature, Operation
from stock.services import Ligne, enregistrer_operation

NOM_COMPTE = "volume"


class Command(BaseCommand):
    help = "Génère des mouvements réalistes en nombre, dans une base vide de développement."

    def add_arguments(self, parser):
        parser.add_argument("--base", required=True, help="nom de la base connectée (garde)")
        parser.add_argument("--mouvements", type=int, default=200_000)
        parser.add_argument("--jours", type=int, default=365)
        parser.add_argument("--magasins", type=int, default=5)
        parser.add_argument("--depots-par-magasin", type=int, default=2)
        parser.add_argument("--articles", type=int, default=500)
        parser.add_argument("--graine", type=int, default=1)

    def handle(self, *args, **options):
        base = connection.settings_dict["NAME"]
        if options["base"] != base:
            raise CommandError(
                f"La base connectée est « {base} », pas « {options['base']} » : rien n'est écrit."
            )
        if Operation.objects.exists():
            raise CommandError("La base contient déjà des opérations : rien n'est écrit.")
        if options["mouvements"] < 1 or options["jours"] < 1:
            raise CommandError("--mouvements et --jours sont des entiers positifs.")
        generateur = Generateur(options, self.stdout)
        generateur.preparer()
        generateur.jouer()
        self.stdout.write(
            f"{Mouvement.objects.count()} mouvements, {Operation.objects.count()} opérations "
            f"sur {options['jours']} jours, dans « {base} »."
        )


class Generateur:
    def __init__(self, options, sortie):
        self.options = options
        self.sortie = sortie
        self.hasard = random.Random(options["graine"])
        self.stock: dict[tuple[int, int], Decimal] = {}
        self.envois: list[tuple[int, list[tuple[int, Decimal]]]] = []  # (destination, lignes)
        self.mouvements = 0

    # Référentiels et compte

    def preparer(self):
        o = self.options
        self.magasins, self.depots = [], []
        for i in range(1, o["magasins"] + 1):
            magasin, _ = Site.objects.get_or_create(
                code=f"VM{i:02}", defaults={"nom": f"Magasin volume {i}", "nature": "magasin"}
            )
            self.magasins.append(magasin.pk)
            for j in range(1, o["depots_par_magasin"] + 1):
                depot, _ = Site.objects.get_or_create(
                    code=f"VD{i:02}{j}",
                    defaults={
                        "nom": f"Dépôt volume {i}-{j}",
                        "nature": "depot",
                        "magasin": magasin,
                    },
                )
                self.depots.append((depot.pk, magasin.pk))
        self.articles = []
        for k in range(1, o["articles"] + 1):
            article, _ = Article.objects.get_or_create(
                code=f"VA{k:05}", defaults={"nom": f"Article volume {k}", "unite": "carton"}
            )
            self.articles.append(article.pk)
        self.poids = [1 / rang for rang in range(1, len(self.articles) + 1)]
        compte, cree = Utilisateur.objects.get_or_create(username=NOM_COMPTE)
        if cree:
            compte.set_unusable_password()
            compte.save()
        compte.user_permissions.add(
            Permission.objects.get(content_type__app_label="comptes", codename="acces_tous_sites")
        )
        self.compte = Utilisateur.objects.get(pk=compte.pk)

    # Gestes

    def geste(self, nature, site, moment, lignes, motif="", reference=""):
        enregistrer_operation(
            self.compte,
            nature=nature,
            site=site,
            date_reelle=moment,
            cle=uuid.uuid4(),
            lignes=lignes,
            motif=motif,
            reference=reference,
            maintenant=moment,
        )
        for ligne in lignes:
            if not ligne.en_transit:
                cle = (ligne.site or site, ligne.article)
                self.stock[cle] = self.stock.get(cle, Decimal(0)) + ligne.quantite
        self.mouvements += len(lignes)

    def choisir(self, nombre):
        return set(self.hasard.choices(self.articles, self.poids, k=nombre))

    def quantite(self, maximum=None):
        q = Decimal(self.hasard.randint(1, 40))
        if self.hasard.random() < 0.1:
            q += Decimal("0.5")
        return q if maximum is None else min(q, maximum)

    def disponibles(self, site, nombre):
        return [
            (a, self.stock[(site, a)])
            for a in self.choisir(nombre)
            if self.stock.get((site, a), 0) > 0
        ]

    def jouer(self):
        o = self.options
        # Le dernier jour simulé est la veille : aucune date réelle dans le futur.
        premier = jour_a_bamako(datetime.now(FUSEAU)) - timedelta(days=o["jours"] + 1)
        tous = self.magasins + [d for d, _ in self.depots]
        debut = datetime.combine(premier, time(7), FUSEAU)
        for site in tous:  # stock initial : un article sur deux, avant tout autre geste
            lignes = [
                Ligne(article=a, quantite=Decimal(self.hasard.randint(20, 200)))
                for a in self.articles[::2]
            ]
            self.geste(Nature.STOCK_INITIAL, site, debut, lignes, reference="volume.xlsx")
        par_jour = max(1, (o["mouvements"] - self.mouvements) // o["jours"])
        for n in range(1, o["jours"] + 1):
            jour = premier + timedelta(days=n)
            self.jouer_jour(jour, par_jour, tous)
            if self.mouvements >= o["mouvements"]:
                break
            if n % 30 == 0:
                self.sortie.write(f"{jour} : {self.mouvements} mouvements")

    def jouer_jour(self, jour: date, par_jour: int, tous: list[int]):
        moment = datetime.combine(jour, time(7), FUSEAU)
        cible = self.mouvements + par_jour
        # Réceptions des envois de la veille, d'abord.
        envois, self.envois = self.envois, []
        for destination, lignes in envois:
            moment += timedelta(seconds=30)
            self.recevoir(destination, lignes, moment)
        while self.mouvements < cible:
            moment += timedelta(seconds=self.hasard.randint(20, 90))
            if moment.date() != jour:  # journée pleine : la suite demain
                break
            self.un_geste(moment, tous)

    def un_geste(self, moment, tous):
        tirage = self.hasard.random()
        h = self.hasard
        if tirage < 0.55:
            site = h.choice(self.magasins)
            lignes = [
                Ligne(article=a, quantite=-self.quantite(dispo))
                for a, dispo in self.disponibles(site, h.randint(1, 8))
            ]
            if lignes:
                self.geste(Nature.LIVRAISON, site, moment, lignes)
        elif tirage < 0.72:
            site = h.choice(tous) if h.random() < 0.3 else h.choice(self.depots)[0]
            lignes = [Ligne(article=a, quantite=self.quantite() * 5) for a in self.choisir(8)]
            self.geste(Nature.ENTREE, site, moment, lignes, reference=f"BL {h.randint(1, 9999)}")
        elif tirage < 0.84:
            origine, destination = h.choice(self.depots)
            if h.random() < 0.2:  # parfois du magasin vers son dépôt
                origine, destination = destination, origine
            choix = [(a, self.quantite(dispo)) for a, dispo in self.disponibles(origine, 5)]
            if choix:
                lignes = [Ligne(article=a, quantite=-q) for a, q in choix] + [
                    Ligne(article=a, quantite=q, site=destination, en_transit=True)
                    for a, q in choix
                ]
                self.geste(Nature.ENVOI, origine, moment, lignes)
                self.envois.append((destination, choix))
        elif tirage < 0.91:
            site = h.choice(tous)
            lignes = []
            for a in self.choisir(2):
                dispo = self.stock.get((site, a), Decimal(0))
                if h.random() < 0.5 and dispo > 0:
                    lignes.append(Ligne(article=a, quantite=-min(Decimal(h.randint(1, 3)), dispo)))
                else:
                    lignes.append(Ligne(article=a, quantite=Decimal(h.randint(1, 3))))
            self.geste(Nature.CORRECTION, site, moment, lignes, motif="recompte")
        elif tirage < 0.97:
            site = h.choice(self.magasins)
            lignes = [Ligne(article=a, quantite=Decimal(h.randint(1, 5))) for a in self.choisir(2)]
            self.geste(Nature.RETOUR, site, moment, lignes, motif="rendu par le client")
        else:
            self.geste(Nature.ANNULATION, h.choice(self.magasins), moment, [], motif="non livré")

    def recevoir(self, destination, envoyees, moment):
        lignes, ecart = [], False
        for article, q in envoyees:
            recu = q
            if self.hasard.random() < 0.05 and q > 1:
                recu, ecart = q - 1, True
            lignes.append(Ligne(article=article, quantite=-q, site=destination, en_transit=True))
            lignes.append(Ligne(article=article, quantite=recu))
        self.geste(
            Nature.RECEPTION,
            destination,
            moment,
            lignes,
            motif="un colis manque" if ecart else "",
        )
