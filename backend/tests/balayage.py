"""Balayage des routes de l'API (A-1, ADR 0002) : réutilisé tel quel par A-2 à A-7.

Une route nouvelle doit :
1. déclarer sa porte (`auth=porte(...)` ou `porte_publique()`, `comptes/portes.py`) ;
2. avoir un exemple d'appel dans `EXEMPLES` ci-dessous : une fonction qui reçoit le
   `Monde` et rend un `Appel` valide ; quand la porte déclare un site, l'appel vise
   `monde.site_interdit` (ou un objet de ce site, pour `OBJET`).

`balayer()` rend la liste des défauts ; le test exige qu'elle soit vide. Il refuse :
une route sans porte ou sans exemple ; une porte publique hors de `PUBLIQUES` ;
toute route DELETE ; un PUT ou un PATCH hors de `MODIFIABLES` (les tables à
insertion seule n'ont ni l'un ni l'autre) ; une route fermée qui ne répond pas 401
sans session, 403 sans le droit, 403 sur un site non autorisé (403 ou 404 pour
`OBJET`, T183), puis passe pour un utilisateur rattaché à ce site (contrôle positif :
un exemple faux ne prouve rien). Une porte superutilisateur (A-18) : 401 sans session, 403
pour un compte à tous les droits qui n'est pas superutilisateur, puis passe pour un
superutilisateur.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from django.contrib.auth.models import Permission
from django.contrib.sessions.backends.db import SessionStore
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from ninja.testing import TestClient

from comptes.models import SiteAutorise, Utilisateur
from comptes.portes import (
    GLOBALE,
    OBJET,
    PERIMETRE,
    Porte,
    PortePublique,
    PorteSuperutilisateur,
)
from referentiels.models import Article, Client, Site
from stock.models import Nature, Operation
from tests import (
    exemples_commandes,
    exemples_inventaires,
    exemples_remplacement,
    exemples_transferts,
)


@dataclass(frozen=True)
class Appel:
    chemin: str
    corps: dict | None = None
    entetes: dict | None = None  # « Idempotency-Key » d'une écriture (ADR 0007)
    fichiers: dict | None = None  # envoi `multipart/form-data` d'un import (I-3)


def fichier_d_exemple() -> SimpleUploadedFile:
    """Un envoi quelconque : le balayage juge la porte et le site, pas le contenu."""
    return SimpleUploadedFile("balayage.xlsx", b"balayage")


@dataclass
class Monde:
    """Données communes aux exemples : deux magasins, un article, un client."""

    site_permis: Site
    site_interdit: Site
    article: Article
    client: Client


@dataclass(frozen=True)
class Route:
    methode: str
    chemin: str  # gabarit, préfixe de l'API exclu : « /articles/{article_id} »
    porte: object


# Routes publiques permises (consigne A-1, T67) : toutes les autres exigent la session.
PUBLIQUES = {("GET", "/sante"), ("GET", "/moi"), ("POST", "/connexion")}

# Seules routes de modification permises : tables modifiables du schéma des données.
# Opérations, mouvements, transferts, réceptions, livraisons, annulations, retours,
# journal d'audit : insertion seule, jamais de PUT ni de PATCH (critère « Intégrité »).
MODIFIABLES = {("PATCH", "/articles/{article_id}"), ("PATCH", "/clients/{client_id}")}
MODIFIABLES.add(("PATCH", "/commandes/{commande_id}/lignes/{article_id}"))  # A-3, non figée
MODIFIABLES.add(("PATCH", "/commandes/{commande_id}"))  # A-17 : la référence (ADR 0019)
MODIFIABLES.add(("PATCH", "/sites/{site_id}"))  # A-14 : nom et archivage
MODIFIABLES.add(("PATCH", "/deplacements/{deplacement_id}"))  # A-23 : un brouillon (ADR 0024)

EXEMPLES: dict[tuple[str, str], Callable[[Monde], Appel]] = {
    ("GET", "/sante"): lambda m: Appel("/sante"),
    ("GET", "/moi"): lambda m: Appel("/moi"),
    ("POST", "/connexion"): lambda m: Appel("/connexion", {"identifiant": "x"}),
    ("POST", "/deconnexion"): lambda m: Appel("/deconnexion"),
    ("POST", "/magasin-courant"): lambda m: Appel(
        "/magasin-courant", {"magasin": m.site_interdit.pk}
    ),
    ("GET", "/articles"): lambda m: Appel("/articles"),
    ("POST", "/articles"): lambda m: Appel("/articles", {"nom": "Balayage"}),
    ("PATCH", "/articles/{article_id}"): lambda m: Appel(
        f"/articles/{m.article.pk}", {"nom": "Balayage"}
    ),
    ("GET", "/articles/{article_id}"): lambda m: Appel(f"/articles/{m.article.pk}"),  # A-11
    ("GET", "/clients"): lambda m: Appel("/clients"),
    ("GET", "/clients/{client_id}"): lambda m: Appel(f"/clients/{m.client.pk}"),  # A-11
    ("POST", "/clients"): lambda m: Appel("/clients", {"nom": "Balayage"}),
    ("PATCH", "/clients/{client_id}"): lambda m: Appel(
        f"/clients/{m.client.pk}", {"nom": "Balayage"}
    ),
    ("GET", "/sites"): lambda m: Appel("/sites"),
    ("POST", "/sites"): lambda m: Appel(  # A-14 : un nom neuf à chaque appel (code donné, M-16)
        "/sites",
        {"nom": f"Balayage {uuid.uuid4().hex}", "nature": "magasin", "vend_son_stock": True},
    ),
    ("GET", "/unites"): lambda m: Appel("/unites"),  # M-16
    ("PATCH", "/sites/{site_id}"): lambda m: Appel(
        f"/sites/{m.site_permis.pk}", {"nom": f"Balayage {uuid.uuid4().hex}"}
    ),
    # A-2 : stock
    ("POST", "/stock/entrees"): lambda m: Appel(
        "/stock/entrees",
        {"site": m.site_interdit.pk, "lignes": [{"article": m.article.pk, "quantite": "1"}]},
        {"Idempotency-Key": str(uuid.uuid4())},
    ),
    ("POST", "/stock/corrections"): lambda m: Appel(
        "/stock/corrections",
        {
            "site": m.site_interdit.pk,
            "lignes": [{"article": m.article.pk, "quantite": "1"}],
            "motif": "Balayage",
        },
        {"Idempotency-Key": str(uuid.uuid4())},
    ),
    ("GET", "/stock/sites/{site_id}"): lambda m: Appel(f"/stock/sites/{m.site_interdit.pk}"),
    ("GET", "/stock/total"): lambda m: Appel("/stock/total"),
    # A-11 : les fichiers Excel du stock et de la fiche
    ("GET", "/stock/sites/{site_id}.xlsx"): lambda m: Appel(
        f"/stock/sites/{m.site_interdit.pk}.xlsx"
    ),
    ("GET", "/stock/total.xlsx"): lambda m: Appel("/stock/total.xlsx"),
    ("GET", "/stock/articles/{article_id}.xlsx"): lambda m: Appel(
        f"/stock/articles/{m.article.pk}.xlsx?site={m.site_interdit.pk}"
    ),
    ("GET", "/stock/articles/{article_id}"): lambda m: Appel(
        f"/stock/articles/{m.article.pk}?site={m.site_interdit.pk}"
    ),
    ("GET", "/operations/{operation_id}"): lambda m: Appel(
        f"/operations/{operation_du_site_interdit(m).pk}"
    ),
    # A-33 : le bon d'une opération en PDF, mêmes droits que son détail
    ("GET", "/operations/{operation_id}.pdf"): lambda m: Appel(
        f"/operations/{operation_du_site_interdit(m).pk}.pdf?format=a5"
    ),
    **exemples_commandes.EXEMPLES,  # A-3
    **exemples_transferts.EXEMPLES,  # A-4
    **exemples_inventaires.EXEMPLES,  # A-24 (ADR 0025)
    **exemples_remplacement.EXEMPLES,  # A-18 (ADR 0020)
    # A-5 : rapports des mouvements
    ("GET", "/rapports/mouvements"): lambda m: Appel(
        f"/rapports/mouvements?site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/mouvements.xlsx"): lambda m: Appel(
        f"/rapports/mouvements.xlsx?site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/mouvements/auteurs"): lambda m: Appel("/rapports/mouvements/auteurs"),
    ("GET", "/rapports/corrections"): lambda m: Appel(
        f"/rapports/corrections?site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/corrections.xlsx"): lambda m: Appel(
        f"/rapports/corrections.xlsx?site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/ruptures"): lambda m: Appel(f"/rapports/ruptures?site={m.site_interdit.pk}"),
    ("GET", "/rapports/ruptures.xlsx"): lambda m: Appel(
        f"/rapports/ruptures.xlsx?site={m.site_interdit.pk}"
    ),
    # A-25 : bilan de période par article
    ("GET", "/rapports/bilan"): lambda m: Appel(f"/rapports/bilan?site={m.site_interdit.pk}"),
    ("GET", "/rapports/bilan.xlsx"): lambda m: Appel(
        f"/rapports/bilan.xlsx?site={m.site_interdit.pk}"
    ),
    **{
        ("GET", f"/rapports/bilan-journalier{suffixe}"): (
            lambda m, suffixe=suffixe: Appel(
                f"/rapports/bilan-journalier{suffixe}?site={m.site_interdit.pk}&jour=2026-12-03"
            )
        )
        for suffixe in ("", ".pdf", ".xlsx")
    },
    # A-6 : rapports des commandes et des clients
    ("GET", "/rapports/commandes"): lambda m: Appel(
        f"/rapports/commandes?site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/commandes.xlsx"): lambda m: Appel(
        f"/rapports/commandes.xlsx?site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/client"): lambda m: Appel(
        f"/rapports/client?client={m.client.pk}&site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/client.xlsx"): lambda m: Appel(
        f"/rapports/client.xlsx?client={m.client.pk}&site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/clients"): lambda m: Appel(f"/rapports/clients?site={m.site_interdit.pk}"),
    ("GET", "/rapports/clients.xlsx"): lambda m: Appel(
        f"/rapports/clients.xlsx?site={m.site_interdit.pk}"
    ),
    # A-29 : liste des retours
    ("GET", "/rapports/retours"): lambda m: Appel(f"/rapports/retours?site={m.site_interdit.pk}"),
    ("GET", "/rapports/retours.xlsx"): lambda m: Appel(
        f"/rapports/retours.xlsx?site={m.site_interdit.pk}"
    ),
    # A-7 : journal d'audit (transit et écarts retirés par A-23, ADR 0024)
    ("GET", "/rapports/audit"): lambda m: Appel("/rapports/audit"),
    ("GET", "/rapports/audit.xlsx"): lambda m: Appel("/rapports/audit.xlsx"),
    **{
        ("GET", f"/rapports/{rapport}.pdf"): (
            lambda m, rapport=rapport: Appel(
                f"/rapports/{rapport}.pdf?format=a5&site={m.site_interdit.pk}"
            )
        )
        for rapport in (
            "mouvements",
            "corrections",
            "ruptures",
            "bilan",
            "commandes",
            "clients",
            "retours",
        )
    },
    ("GET", "/rapports/client.pdf"): lambda m: Appel(
        f"/rapports/client.pdf?format=a5&client={m.client.pk}&site={m.site_interdit.pk}"
    ),
    ("GET", "/rapports/audit.pdf"): lambda m: Appel("/rapports/audit.pdf?format=a5"),
    # I-1 : imports ; porte sans site, refusée avant la lecture du fichier (401, 403)
    ("POST", "/imports/articles/apercu"): lambda m: Appel("/imports/articles/apercu"),
    ("POST", "/imports/articles"): lambda m: Appel("/imports/articles"),
    ("GET", "/imports/articles/gabarit.xlsx"): lambda m: Appel("/imports/articles/gabarit.xlsx"),
    # I-2 : imports des clients, même porte
    ("POST", "/imports/clients/apercu"): lambda m: Appel("/imports/clients/apercu"),
    ("POST", "/imports/clients"): lambda m: Appel("/imports/clients"),
    ("GET", "/imports/clients/gabarit.xlsx"): lambda m: Appel("/imports/clients/gabarit.xlsx"),
    # I-3 : stock initial ; le site du chemin est exigé avant la lecture du fichier
    ("GET", "/imports/stock-initial/gabarit.xlsx"): lambda m: Appel(
        "/imports/stock-initial/gabarit.xlsx"
    ),
    ("POST", "/imports/stock-initial/{site_id}/apercu"): lambda m: Appel(
        f"/imports/stock-initial/{m.site_interdit.pk}/apercu",
        fichiers={"fichier": fichier_d_exemple()},
    ),
    ("POST", "/imports/stock-initial/{site_id}"): lambda m: Appel(
        f"/imports/stock-initial/{m.site_interdit.pk}",
        entetes={"Idempotency-Key": str(uuid.uuid4())},
        fichiers={"fichier": fichier_d_exemple()},
    ),
}


def operation_du_site_interdit(monde: Monde) -> Operation:
    """Une opération sans ligne sur `site_interdit`, pour les routes dont le site vient
    d'une opération (A-2)."""
    auteur, _ = Utilisateur.objects.get_or_create(username="balayage_auteur")
    return Operation.objects.create(
        nature=Nature.ENTREE,
        site=monde.site_interdit,
        auteur=auteur,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
    )


def creer_monde() -> Monde:
    return Monde(
        site_permis=Site.objects.create(code="BALA", nom="Balayage A", nature="magasin"),
        site_interdit=Site.objects.create(code="BALB", nom="Balayage B", nature="magasin"),
        article=Article.objects.create(code="BALART", nom="Article du balayage"),
        client=Client.objects.create(nom="Client du balayage"),
    )


def routes(api) -> list[Route]:
    """Toutes les routes enregistrées, lues dans les routeurs (pas dans le schéma OpenAPI :
    une route `include_in_schema=False` n'y échappe pas)."""
    trouvees = []
    for routeur in api._get_bound_routers():
        for chemin, vue in routeur.path_operations.items():
            complet = "/" + "/".join(p.strip("/") for p in (routeur.prefix, chemin) if p.strip("/"))
            for operation in vue.operations:
                portes = list(operation.auth_callbacks)
                porte = portes[0] if len(portes) == 1 else None
                for methode in operation.methods:
                    trouvees.append(Route(methode.upper(), complet, porte))
    return trouvees


@dataclass
class Balayage:
    api: object
    monde: Monde
    exemples: dict = field(default_factory=lambda: EXEMPLES)
    publiques: set = field(default_factory=lambda: PUBLIQUES)
    modifiables: set = field(default_factory=lambda: MODIFIABLES)
    _comptes: dict = field(default_factory=dict)

    def appeler(self, route: Route, appel: Appel, utilisateur) -> tuple[int, dict]:
        client = TestClient(self.api)
        options = {"user": utilisateur} if utilisateur is not None else {}
        if route.chemin == "/magasin-courant":
            options["session"] = SessionStore()
        if appel.corps is not None:
            options["json"] = appel.corps
        if appel.entetes:
            options["headers"] = appel.entetes
        if appel.fichiers:
            options["FILES"] = appel.fichiers
        reponse = client.request(route.methode, appel.chemin, **options)
        try:
            corps = reponse.json()
        except ValueError:
            corps = {}
        return reponse.status_code, corps if isinstance(corps, dict) else {}

    def compte(self, droit: str | None, sites: tuple[Site, ...]) -> Utilisateur:
        """Utilisateur rattaché à `sites`, avec `droit` seul (ou aucun)."""
        cle = (droit, tuple(s.pk for s in sites))
        if cle not in self._comptes:
            u = Utilisateur.objects.create_user(username=f"balayage{len(self._comptes)}")
            for site in sites:
                SiteAutorise.objects.create(utilisateur=u, site=site)
            if droit:
                app_label, _, codename = droit.partition(".")
                u.user_permissions.add(
                    Permission.objects.get(content_type__app_label=app_label, codename=codename)
                )
            self._comptes[cle] = Utilisateur.objects.get(pk=u.pk)  # sans cache de droits
        return self._comptes[cle]

    def defauts(self) -> list[str]:
        defauts = []
        for route in routes(self.api):
            defauts += [f"{route.methode} {route.chemin} : {d}" for d in self.defauts_de(route)]
        return defauts

    def defauts_de(self, route: Route) -> list[str]:
        cle = (route.methode, route.chemin)
        if route.methode == "DELETE":
            return ["route DELETE : rien ne s'efface (CONTEXT.md, critère « Intégrité »)"]
        if route.methode in ("PUT", "PATCH") and cle not in self.modifiables:
            return ["PUT ou PATCH hors de MODIFIABLES (table à insertion seule ?)"]
        if not isinstance(route.porte, Porte | PortePublique | PorteSuperutilisateur):
            return ["aucune porte déclarée (auth=porte(...), comptes/portes.py)"]
        if route.porte.publique:
            return [] if cle in self.publiques else ["porte publique hors de PUBLIQUES"]
        if cle not in self.exemples:
            return ["aucun exemple d'appel dans tests/balayage.py"]
        appel = self.exemples[cle](self.monde)
        m = self.monde
        statut, _ = self.appeler(route, appel, None)
        if statut != 401:
            return [f"sans session : {statut} au lieu de 401"]
        if isinstance(route.porte, PorteSuperutilisateur):
            return self.defauts_superutilisateur(route, appel)
        defauts = []
        if route.porte.droit:
            sans_droit = self.compte(None, (m.site_permis, m.site_interdit))
            statut, corps = self.appeler(route, appel, sans_droit)
            if statut != 403 or corps.get("droit") != route.porte.droit:
                defauts.append(f"sans le droit : {statut} {corps} au lieu de 403")
        if route.porte.site not in (GLOBALE, PERIMETRE):
            autre_site = self.compte(route.porte.droit, (m.site_permis,))
            statut, corps = self.appeler(route, appel, autre_site)
            permis = (403, 404) if route.porte.site == OBJET else (403,)
            if statut not in permis:
                defauts.append(f"site non autorisé : {statut} {corps} au lieu de {permis}")
            # Contrôle positif : rattaché au site visé, le même appel passe ; sinon le refus
            # ci-dessus pouvait venir d'un exemple faux (id inconnu, autre droit manquant).
            rattache = self.compte(route.porte.droit, (m.site_permis, m.site_interdit))
            statut, corps = self.appeler(route, appel, rattache)
            if statut in (401, 403, 404):
                defauts.append(f"exemple refusé même sur un site autorisé : {statut} {corps}")
        return defauts

    def defauts_superutilisateur(self, route: Route, appel: Appel) -> list[str]:
        """Porte superutilisateur (A-18, ADR 0020) : un compte à tous les droits et tous les
        sites, mais pas superutilisateur, reçoit 403 (`droit: superutilisateur`) ; un
        superutilisateur passe (contrôle positif). Le site n'est pas essayé : le
        superutilisateur les lit tous (ADR 0002)."""
        defauts = []
        statut, corps = self.appeler(route, appel, self.compte_a_tous_les_droits())
        if statut != 403 or corps.get("droit") != route.porte.droit:
            defauts.append(f"compte à tous les droits : {statut} {corps} au lieu de 403")
        superutilisateur = Utilisateur.objects.create_superuser(
            username=f"balayage_super{uuid.uuid4().hex[:8]}"
        )
        statut, corps = self.appeler(route, appel, superutilisateur)
        if statut in (401, 403, 404):
            defauts.append(f"exemple refusé au superutilisateur : {statut} {corps}")
        return defauts

    def compte_a_tous_les_droits(self) -> Utilisateur:
        """Chaque droit de la base et les deux sites du monde, sans `is_superuser`."""
        if "tous" not in self._comptes:
            u = Utilisateur.objects.create_user(username="balayage_tous_les_droits")
            for site in (self.monde.site_permis, self.monde.site_interdit):
                SiteAutorise.objects.create(utilisateur=u, site=site)
            u.user_permissions.set(Permission.objects.all())
            self._comptes["tous"] = Utilisateur.objects.get(pk=u.pk)
        return self._comptes["tous"]
