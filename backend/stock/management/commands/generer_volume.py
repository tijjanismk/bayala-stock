"""Remplit une base de développement ou de mesure de mouvements réalistes (M-11, D-5).

Jamais sur une vraie base : `--base` doit nommer la base connectée, et la base ne
doit contenir aucune opération. Tout passe par le service de M-3
(`enregistrer_operation`), trois natures jouées directement (stock initial, entrée,
correction) ; l'envoi et la réception passent par leurs
gestes (`stock/transferts.py`, M-10), qui écrivent leur `Transfert` et leur
`Reception` ; chaque livraison sert une vraie commande, créée juste avant par le
service de M-6 et livrée en entier par `livrer` (M-7, T102) ; chaque annulation
porte sur une commande d'une unité, créée juste avant et annulée en entier par
`annuler_non_livre` (M-8, T108), article et cause tournant par un compteur, sans
tirage de hasard de plus ; chaque retour passe par `recevoir_retour` (M-9, T119) sur la
dernière livraison du magasin tiré qui a encore à rendre, une unité au plus, cause
tournant par un compteur (`client`, `erreur_saisie`) ; une reprise pour erreur est
suivie, au même instant, de la livraison du reste qu'elle rouvre : toute commande finit
soldée ; `maintenant` vaut
la date réelle simulée, sinon l'antidatage borné à sept jours (H35) refuserait
l'historique. La commande tient son propre stock : aucun retrait n'est refusé ;
chaque envoi est reçu en entier le lendemain, parfois avec un écart (le transit
reste à zéro ou plus). Un inventaire (M-24, ADR 0025) est joué une fois, sans hasard, avant le
premier jour : compté à l'heure simulée, validé une seconde après, puis clos.

Forme du volume : quelques articles très demandés et une longue traîne (poids
1 / rang), des livraisons sur les magasins, des entrées surtout sur les dépôts,
des envois des dépôts vers leur magasin, reçus le lendemain, parfois avec écart.
Les magasins vendent donc leur propre stock (`vend_son_stock`, ADR 0023) et ont chacun
au moins un dépôt (`--depots-par-magasin` vaut 1 au moins).
"""

import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise, Utilisateur
from metier.commandes import CAUSES_ANNULATION, CAUSES_RETOUR
from metier.dates import FUSEAU, jour_a_bamako
from referentiels.models import Article, Client, Site
from stock.inventaires import (
    clore_inventaire,
    compter_ligne,
    ouvrir_inventaire,
    valider_inventaire,
)
from stock.models import Mouvement, Nature, Operation
from stock.services import Ligne, enregistrer_operation
from stock.transferts import envoyer_transfert, recevoir_transfert

NOM_COMPTE = "volume"
CODE_SITE = r"^(VM[0-9]{2,}|VD[0-9]{3,})$"  # codes créés par `preparer`
CODE_ARTICLE = r"^VA[0-9]{5,}$"
OUVERTURE, FERMETURE = time(7), time(23)  # une journée de saisie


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
        for nom in ("mouvements", "jours", "magasins", "depots_par_magasin", "articles"):
            if options[nom] < 1:
                option = "--" + nom.replace("_", "-")
                raise CommandError(f"{option} est un entier positif : rien n'est écrit.")
        if Operation.objects.exists():
            raise CommandError("La base contient déjà des opérations : rien n'est écrit.")
        etrangers = Site.objects.exclude(code__regex=CODE_SITE).count()
        etrangers += Article.objects.exclude(code__regex=CODE_ARTICLE).count()
        if etrangers:
            raise CommandError(
                f"La base contient {etrangers} site(s) ou article(s) qui ne viennent pas de "
                "cette commande : rien n'est écrit."
            )
        generateur = Generateur(options, self.stdout)
        generateur.preparer()
        generateur.jouer()
        if generateur.mouvements < options["mouvements"]:
            raise CommandError(
                f"{generateur.mouvements} mouvements écrits sur {options['mouvements']} "
                "demandés : volume non atteint."
            )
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
        # (transfert, destination, lignes) des envois à recevoir le lendemain
        self.envois: list[tuple[int, int, list[tuple[int, Decimal]]]] = []
        self.mouvements = 0
        self.annulations = 0  # compteur : article et cause de chaque annulation (T108)
        self.retours = 0  # compteur : cause de chaque retour (T119)
        # par magasin, les lignes livrées qu'on peut encore rendre :
        # [livraison, commande, article, quantité encore rendable]
        self.livrees: dict[int, list[list]] = {}

    # Référentiels et compte

    def preparer(self):
        o = self.options
        self.magasins, self.depots = [], []
        for i in range(1, o["magasins"] + 1):
            magasin, _ = Site.objects.get_or_create(
                code=f"VM{i:02}",
                defaults={
                    "nom": f"Magasin volume {i}",
                    "nature": "magasin",
                    "vend_son_stock": True,  # livré et réapprovisionné sur place (ADR 0023)
                },
            )
            self.magasins.append(magasin.pk)
            for j in range(1, o["depots_par_magasin"] + 1):
                depot, _ = Site.objects.get_or_create(
                    code=f"VD{i:02}{j}",
                    defaults={
                        "nom": f"Entrepôt volume {i}-{j}",
                        "nature": "depot",
                        "magasin": magasin,
                    },
                )
                self.depots.append((depot.pk, magasin.pk))
        self.articles = []
        for k in range(1, o["articles"] + 1):
            article, _ = Article.objects.get_or_create(
                code=f"VA{k:05}", defaults={"nom": f"Article volume {k}", "unite_id": "carton"}
            )
            self.articles.append(article.pk)
        self.poids = [1 / rang for rang in range(1, len(self.articles) + 1)]
        compte, cree = Utilisateur.objects.get_or_create(username=NOM_COMPTE)
        if cree:
            compte.set_unusable_password()
            compte.save()
        SiteAutorise.objects.bulk_create(
            [SiteAutorise(utilisateur=compte, site_id=pk) for pk in self.magasins],
            ignore_conflicts=True,
        )
        compte.user_permissions.add(
            *Permission.objects.filter(  # gestes du transfert (M-10) et de l'inventaire (M-24)
                content_type__app_label="stock",
                codename__in=[
                    "envoyer_transfert",
                    "recevoir_transfert",
                    "saisir_inventaire",
                    "valider_inventaire",
                ],
            ),
            *Permission.objects.filter(  # commande, livraison, annulation, retour (M-6 à M-9)
                content_type__app_label="commandes",
                codename__in=["saisir_commande", "livrer", "annuler_non_livre", "recevoir_retour"],
            ),
        )
        self.client, _ = Client.objects.get_or_create(nom="Client volume")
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
        """Articles tirés (poids 1/rang), sans doublon, dans l'ordre de leur code : le
        tirage ne dépend que de la graine, jamais des clés primaires (pas de `set`)."""
        rangs = self.hasard.choices(range(len(self.articles)), self.poids, k=nombre)
        return [self.articles[rang] for rang in sorted(dict.fromkeys(rangs))]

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
        self.chaque_nature(premier + timedelta(days=1))
        # Cible cumulée : un jour en retard se rattrape le lendemain.
        initial, reste = self.mouvements, max(0, o["mouvements"] - self.mouvements)
        for n in range(1, o["jours"] + 1):
            jour = premier + timedelta(days=n)
            self.jouer_jour(jour, initial + reste * n // o["jours"], tous)
            if self.mouvements >= o["mouvements"]:
                break
            if n % 30 == 0:
                self.sortie.write(f"{jour} : {self.mouvements} mouvements")

    def chaque_nature(self, jour: date):
        """Avant l'ouverture du premier jour, chaque nature une fois, sans hasard : un
        petit volume les contient toutes. L'article de rang 1 a son stock initial."""
        moment = datetime.combine(jour, time(6), FUSEAU)
        article, (depot, magasin) = self.articles[0], self.depots[0]
        un = Decimal(1)

        def ensuite():
            nonlocal moment
            moment += timedelta(seconds=1)
            return moment

        self.geste(Nature.ENTREE, depot, ensuite(), [Ligne(article, un)], reference="BL 1")
        self.livrer(magasin, [(article, un)], ensuite())
        self.geste(Nature.CORRECTION, magasin, ensuite(), [Ligne(article, un)], motif="recompte")
        self.retourner(magasin, ensuite(), "erreur_saisie")  # reprise, puis livraison du reste
        self.retourner(magasin, ensuite(), "client")  # sur la livraison du reste
        self.annuler(magasin, ensuite())
        transfert = self.envoyer(depot, magasin, [(article, un)], ensuite())
        self.recevoir(transfert, magasin, [(article, un)], ensuite())
        self.inventorier(depot, article, ensuite(), ensuite())

    def inventorier(self, site, article, compte_le, valide_le):
        """Un inventaire d'un article, compté une unité de moins que le stock (une de plus
        s'il est vide), validé puis clos par ses gestes (M-24, ADR 0025), sans hasard."""
        stock = self.stock.get((site, article), Decimal(0))
        compte = stock - 1 if stock >= 1 else stock + 1
        inventaire = ouvrir_inventaire(self.compte, site=site, cle=uuid.uuid4()).inventaire
        compter_ligne(
            self.compte,
            inventaire.pk,
            article=article,
            quantite=compte,
            compte_le=compte_le,
            maintenant=compte_le,
        )
        valider_inventaire(self.compte, inventaire.pk, cle=uuid.uuid4(), maintenant=valide_le)
        clore_inventaire(self.compte, inventaire.pk)
        self.stock[(site, article)] = compte
        self.mouvements += 1

    def jouer_jour(self, jour: date, cible: int, tous: list[int]):
        """Joue des gestes jusqu'à `cible` mouvements, ou jusqu'à la fermeture."""
        moment = datetime.combine(jour, OUVERTURE, FUSEAU)
        fermeture = datetime.combine(jour, FERMETURE, FUSEAU)
        # Réceptions des envois de la veille, d'abord.
        envois, self.envois = self.envois, []
        for transfert, destination, lignes in envois:
            moment += timedelta(seconds=1)
            self.recevoir(transfert, destination, lignes, moment)
        while self.mouvements < cible and moment < fermeture:
            # Cadence tirée du reste à faire (deux mouvements par geste au moins, en
            # moyenne) : jusqu'à 57 600 gestes par jour, au moins une seconde chacun.
            gestes = max(1, (cible - self.mouvements) // 2)
            pas = (fermeture - moment) / gestes * self.hasard.uniform(0.2, 1.0)
            moment += max(pas, timedelta(seconds=1))  # la journée finit toujours
            self.un_geste(moment, tous)

    def un_geste(self, moment, tous):
        tirage = self.hasard.random()
        h = self.hasard
        if tirage < 0.55:
            site = h.choice(self.magasins)
            choix = [
                (a, self.quantite(dispo)) for a, dispo in self.disponibles(site, h.randint(1, 8))
            ]
            if choix:
                self.livrer(site, choix, moment)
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
                transfert = self.envoyer(origine, destination, choix, moment)
                self.envois.append((transfert, destination, choix))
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
            self.retourner(h.choice(self.magasins), moment)
        else:
            self.annuler(h.choice(self.magasins), moment)

    def livrer(self, magasin, choix, moment):
        """Une commande du client du volume, créée puis livrée en entier au même instant
        (B7 permet l'égalité) par les gestes de M-6 et M-7 : elle est soldée aussitôt."""
        commande = creer_commande(
            self.compte,
            client=self.client,
            magasin=magasin,
            date_reelle=moment,
            cle=uuid.uuid4(),
            lignes=[LigneDemandee(article=a, quantite=q) for a, q in choix],
            maintenant=moment,
        ).commande
        self.livrer_commande(commande.pk, magasin, choix, moment)

    def livrer_commande(self, commande, magasin, choix, moment):
        """Livraison par `livrer` (M-7) ; ses lignes deviennent rendables (M-9)."""
        livraison = livrer(
            self.compte,
            commande,
            site=magasin,
            date_reelle=moment,
            cle=uuid.uuid4(),
            lignes=choix,
            maintenant=moment,
        ).livraison
        rendables = self.livrees.setdefault(magasin, [])
        for article, q in choix:
            self.stock[(magasin, article)] -= q
            rendables.append([livraison.pk, commande, article, q])
        self.mouvements += len(choix)

    def retourner(self, magasin, moment, cause=None):
        """Un retour par `recevoir_retour` (M-9, T119) : la dernière ligne livrée du
        magasin qui a encore à rendre, une unité au plus ; cause donnée (`chaque_nature`)
        ou par compteur, sans tirage de hasard. Une reprise pour erreur rouvre la commande :
        le reste rouvert est livré au même instant (B7 permet l'égalité), la commande
        redevient soldée."""
        rendables = self.livrees.get(magasin, [])
        while rendables and rendables[-1][3] <= 0:
            rendables.pop()
        if not rendables:
            return
        livraison, commande, article, rendable = rendables[-1]
        q = min(Decimal(1), rendable)
        if cause is None:
            cause = CAUSES_RETOUR[self.retours % len(CAUSES_RETOUR)]
            self.retours += 1
        recevoir_retour(
            self.compte,
            livraison,
            site=magasin,
            date_reelle=moment,
            cle=uuid.uuid4(),
            cause=cause,
            motif="rendu par le client" if cause == "client" else "livraison saisie en trop",
            lignes=[(article, q)],
            maintenant=moment,
        )
        rendables[-1][3] -= q
        self.stock[(magasin, article)] = self.stock.get((magasin, article), Decimal(0)) + q
        self.mouvements += 1
        if cause == "erreur_saisie":
            self.livrer_commande(commande, magasin, [(article, q)], moment)

    def annuler(self, magasin, moment):
        """Une commande d'une unité, du client du volume, créée puis annulée en entier au
        même instant (B7 permet l'égalité) par les gestes de M-6 et M-8 : elle est soldée
        aussitôt, sans mouvement. Article et cause tournent par un compteur, sans tirage
        de hasard (T108) : le rapport des ruptures porte sur plusieurs articles."""
        n = self.annulations
        self.annulations += 1
        commande = creer_commande(
            self.compte,
            client=self.client,
            magasin=magasin,
            date_reelle=moment,
            cle=uuid.uuid4(),
            lignes=[
                LigneDemandee(article=self.articles[n % len(self.articles)], quantite=Decimal(1))
            ],
            maintenant=moment,
        ).commande
        annuler_non_livre(
            self.compte,
            commande,
            date_reelle=moment,
            cle=uuid.uuid4(),
            cause=CAUSES_ANNULATION[n % len(CAUSES_ANNULATION)],
            motif="non livré",
            toute_la_commande=True,
            maintenant=moment,
        )

    def envoyer(self, origine, destination, choix, moment) -> int:
        """Envoi par son geste (M-10) ; rend le numéro du transfert."""
        enregistrement = envoyer_transfert(
            self.compte,
            site=origine,
            site_destination=destination,
            date_reelle=moment,
            cle=uuid.uuid4(),
            lignes=choix,
            maintenant=moment,
        )
        for article, q in choix:
            self.stock[(origine, article)] -= q
        self.mouvements += 2 * len(choix)
        return enregistrement.operation.pk

    def recevoir(self, transfert, destination, envoyees, moment):
        """Réception complète, parfois avec un écart d'une unité (H37), par son geste."""
        lignes, ecart = [], False
        for article, q in envoyees:
            recu = q
            if self.hasard.random() < 0.05 and q > 1:
                recu, ecart = q - 1, True
            lignes.append((article, recu))
        recevoir_transfert(
            self.compte,
            transfert=transfert,
            site=destination,
            date_reelle=moment,
            cle=uuid.uuid4(),
            lignes=lignes,
            motif="un colis manque" if ecart else "",
            maintenant=moment,
        )
        for article, recu in lignes:
            cle = (destination, article)
            self.stock[cle] = self.stock.get(cle, Decimal(0)) + recu
        self.mouvements += len(envoyees) + len(lignes)
