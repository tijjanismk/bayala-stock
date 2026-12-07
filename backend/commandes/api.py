"""Routes des commandes, des livraisons et des annulations du non-livré (A-3).

Chaque route appelle le service de M-6 à M-8, qui juge droit, saisie, verrou et
périmètre ; la route ne fait que lire la requête et mettre en forme la réponse.

- Une commande se cherche d'abord dans les sites que l'utilisateur lit : inconnue
  ou d'un autre site, même réponse, 404 « Commande inconnue. » (T183, T191).
- Créer une commande, livrer, annuler exigent l'en-tête `Idempotency-Key`
  (`config.idempotence`, ADR 0007) ; le même envoi rejoué rend 201 et le même corps
  (T195) : une livraison ou une annulation se décrit par ses seules lignes.
- Sans `date_reelle`, le serveur prend son heure (consigne « API ») ; aucune route ne
  transmet `date_saisie` (H58).
- Une commande figée ne se modifie plus : 409 (`CommandeFigee`, T192). Retirer une
  ligne passe par `POST …/retrait` : aucune route DELETE (T194).
- Les lectures demandent la session et le périmètre, sans droit (T196) ; un filtre
  sur un magasin hors du périmètre rend une liste vide (T197).
- Quantités : chaînes décimales en entrée comme en sortie, jamais de flottant.
- Retours (A-4) : `POST /livraisons/{id}/retours` ; une livraison d'un autre site répond
  comme une inconnue (404, T183) ; saisie stricte (T201) ; sans date, l'heure du serveur,
  y compris pour une reprise, dont l'écran propose la date de la livraison (T203) ; les
  livraisons d'une commande se lisent avec le retournable de chaque ligne (T200).
- Référence (A-17, ADR 0019) : `reference` à la création et dans les sorties ; `PATCH
  /commandes/{id}` la pose, la change ou l'efface, y compris figée, où le service exige un
  superutilisateur (403, `droit`) ; `GET /commandes?reference=` cherche un morceau, sans casse.
- Sites (A-13, ADR 0015, 0016) : `POST …/livraisons/sites` livre depuis le magasin et ses
  dépôts en un geste ; `GET /magasins/{id}/emplacements` dit le stock présent des articles
  dans le magasin et ses dépôts, sans rien réserver ; le retour revient au site livreur.
- Site de la ligne (A-19, ADR 0022) : une ligne est (article, site) ; `site` est facultatif
  à l'entrée, le magasin à la création et la ligne unique de l'article ailleurs (T640) ; il
  est dans chaque sortie. `…/lignes/{article_id}` se précise par `?site=`. La livraison part
  du site des lignes (`lignes` de `…/livraisons/sites`, `depuis` et `motif` pour le
  superutilisateur) ; les emplacements ne rendent que les sites qui ont du stock.
- Magasin sans stock propre (A-22, ADR 0023) : une ligne sans site prend le site par défaut
  (le magasin s'il vend son stock, sinon son seul entrepôt) ; sinon 422 sur sa ligne
  (« Indiquez l'entrepôt de cette ligne. ») ; les emplacements ne rendent pas un magasin à
  « non », et rendent son seul entrepôt même à zéro quand aucun site n'a l'article.
- Commande livrée dans le même geste (A-16, T660 à T664) : `POST /commandes` avec
  `livrer_maintenant` crée puis livre depuis les sites des lignes, dans une transaction et
  sous une clé ; stock manquant : tout refusé ; la réponse porte les `livraisons`.
- Annuler et remplacer (A-18, ADR 0020) : routes dans `commandes/api_remplacement.py` ; les
  sorties d'une livraison, d'une annulation et d'un retour disent « remplace » et « remplacé
  par » (id et numéro) ; une livraison remplacée a un retournable nul (T924) ; la date réelle
  du corrigé y est obligatoire (T923, porteur le 2026-12-03), contrairement aux autres routes.
- Lectures pour remplacer (A-28) : chaque livraison de `GET …/livraisons` porte ses `retours`
  vivants (id, cause, motif, date, lignes) ; `GET …/annulations` rend les annulations de la
  commande, remplacées comprises, avec leurs liens.
- Liste à livrer (A-31) : chaque commande de `GET /commandes` porte le quartier du client
  (jamais le téléphone, T215), `nombre_lignes`, `lignes_a_livrer` (reste > 0) et
  `livraison_commencee` (du livré réel : livré moins repris pour erreur, sur une ligne au
  moins ; `figee_le` ne le dit pas, une annulation seule la pose). Cumuls : ceux des rapports
  (`rapports/commandes.py`), en une requête pour la page. `tri` (`date_reelle`, `client_nom`,
  `numero`) et `sens` suivent `rapports/tri.py` (T700, T701), et la page redit le tri
  appliqué ; sans `tri`, récentes d'abord, sauf `etat=ouvertes` : les plus anciennes d'abord.
  `livraison=jamais` : aucun livré réel ; `livraison=partielle` : du livré réel et la commande
  n'est pas soldée. `depuis`, `jusqua` : jours de la date réelle, compris, à Bamako (T23).
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from django.db.models import Count, Exists, F, OuterRef, Q
from django.http import Http404
from ninja import Field, Query, Router, Schema, Status
from pydantic import StrictInt, StrictStr

from comptes.perimetre import SiteNonAutorise, sites_en_lecture
from comptes.portes import OBJET, PERIMETRE, porte
from config.erreurs import Erreur
from config.horloge import dater
from config.idempotence import lire_cle
from config.pagination import Page, Pagination, paginer
from documents.fiches import commande_pdf
from documents.pdf import FICHIER_PDF, Format
from metier.commandes import reste_a_livrer
from metier.erreurs import RefusMetier
from metier.numeros import cle_de_commande, numero_commande, numero_operation
from metier.referentiels import site_par_defaut
from rapports.commandes import lignes_lisibles
from rapports.commun import Periode, debut, fin, periode
from rapports.tri import Ordre, Sens, ordonner, reglage
from referentiels.models import Article, Site
from stock.api import DateReelle, LiensDeRemplacement, liens_de_remplacement
from stock.api import LigneSaisie as LigneStricte
from stock.avertissement import LigneAvertie, Negatifs, stock_negatif, stocks_negatifs
from stock.models import Solde
from stock.services import CleDejaUtilisee

from .annulations import annuler_non_livre
from .livraisons import livrer, livrer_depuis_sites
from .livree import creer_et_livrer, remettre_les_rangs
from .models import Annulation, Commande, Livraison, Retour
from .retours import DROIT as DROIT_RETOUR
from .retours import recevoir_retour
from .services import (
    LigneDemandee,
    ajouter_ligne,
    changer_quantite,
    changer_reference,
    changer_site,
    retirer_ligne,
    sommes_annulees,
    sommes_livrees,
    sommes_reprises,
    sommes_retournees,
)

router = Router(tags=["commandes"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
ECRITURE = {400: Erreur, 404: Erreur, 409: Erreur, **ERREURS}
MESSAGE_INCONNUE = "Commande inconnue."
MESSAGE_LIVRAISON_INCONNUE = "Livraison inconnue."

Quantite = Field(min_length=1, max_length=30, description="Chaîne décimale, « 12.5 »")


class Saisie(Schema):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}


class LigneSaisie(Saisie):
    article: int
    quantite: str = Quantite


class LigneDeCommande(LigneSaisie):
    """Une ligne de commande saisie : le site est celui de la ligne, absent le magasin
    de la commande (création) ou la ligne unique de l'article (annulation), T640."""

    site: int | None = None


def paires(lignes: list[LigneSaisie]) -> list[tuple[int, str]]:
    return [(ligne.article, ligne.quantite) for ligne in lignes]


# Sorties


class CommandeDeBase(Schema):
    """Ce que la liste, la fiche et la création disent toutes d'une commande ; jamais rendu
    seul : `CommandeResume` (la liste) et `CommandeDetail` (la fiche) en héritent."""

    id: int
    numero: str  # « CMD-42 » (ADR 0018)
    client_id: int
    client_nom: str
    magasin_id: int
    magasin_code: str
    magasin_nom: str
    date_reelle: datetime
    date_saisie: datetime
    figee_le: datetime | None
    soldee_le: datetime | None
    reference: str | None  # texte libre, 50 caractères au plus (ADR 0019)

    @staticmethod
    def resolve_numero(obj) -> str:
        return numero_commande(obj["id"] if isinstance(obj, dict) else obj.pk)


class LigneDetail(Schema):
    id: int
    site_id: int  # le site de la ligne : le magasin ou l'un de ses dépôts (ADR 0022)
    site_code: str
    site_nom: str
    article_id: int
    article_code: str
    article_nom: str
    unite: str
    quantite: Decimal
    livre: Decimal
    annule: Decimal
    repris: Decimal
    reste: Decimal


class CommandeDetail(CommandeDeBase):
    lignes: list[LigneDetail]


class CommandeResume(CommandeDeBase):
    """Une commande de la liste : ce que l'écran « Livrer » montre sans rien déduire (A-31).
    Le nom reste celui du contrat ; la fiche et la création ne gagnent aucun de ces champs."""

    client_quartier: str  # vide si le client n'en a pas ; jamais le téléphone (T215)
    nombre_lignes: int
    lignes_a_livrer: int  # lignes dont le reste à livrer est positif
    livraison_commencee: bool  # du livré réel (livré moins repris pour erreur) sur une ligne


# Tri de la liste (A-31) : la convention des rapports (`rapports/tri.py`, T700, T701). Un
# numéro se trie par l'identifiant ; l'ordre est total (la date, puis l'identifiant).
COLONNES_DE_TRI = {
    "date_reelle": ("date_reelle",),
    "client_nom": ("client_nom",),
    "numero": ("id",),
}
ORDRE = Ordre(COLONNES_DE_TRI, defaut="date_reelle", sens="desc", depart=("date_reelle", "id"))
# Les commandes ouvertes attendent : la plus ancienne d'abord (porteur, 2026-12-05).
ORDRE_DES_OUVERTES = Ordre(
    COLONNES_DE_TRI, defaut="date_reelle", sens="asc", depart=("date_reelle", "id")
)
TriCommandes = Literal[tuple(COLONNES_DE_TRI)]


class PageCommandes(Page):
    elements: list[CommandeResume]
    tri: TriCommandes  # le tri appliqué, défauts compris : l'écran ne le déduit pas (T740)
    sens: Sens


class LigneDuGeste(LigneAvertie):
    """`stock_negatif`, à l'écriture, est le stock écrit sur le site de l'opération (d'où part
    la livraison, où revient le retour), pas sur `site_id`."""

    # A-30, T1060 : la clé est (site de l'opération, article).

    article_id: int
    site_id: int  # le site de la ligne de commande servie, pas celui d'où part la livraison
    site_code: str
    quantite: Decimal


class LivraisonSortie(LiensDeRemplacement):  # A-18 : « remplace », « remplacé par »
    id: int
    numero: str  # « LIV-1234 » (ADR 0018)
    commande_id: int
    commande_numero: str
    operation_id: int
    site_id: int
    site_code: str  # A-13 : le magasin ou l'un de ses dépôts (ADR 0015)
    site_nom: str
    date_reelle: datetime
    lignes: list[LigneDuGeste]


class LivraisonsSortie(Schema):
    livraisons: list[LivraisonSortie]  # une par site, par id de site croissant (T340)


class AnnulationSortie(LiensDeRemplacement):
    id: int
    numero: str  # « ANN-17 »
    commande_id: int
    commande_numero: str
    operation_id: int
    date_reelle: datetime
    cause: str
    motif: str
    lignes: list[LigneDuGeste]


# Lecture


def avec_noms(requete):
    """Les commandes avec le nom du client, le code et le nom du magasin."""
    return requete.annotate(
        client_nom=F("client__nom"), magasin_code=F("magasin__code"), magasin_nom=F("magasin__nom")
    )


def commande_lue(request, commande_id: int) -> Commande:
    """La commande si l'utilisateur lit son magasin ; sinon 404, comme une inconnue (T183)."""
    commande = Commande.objects.filter(
        pk=commande_id, magasin__in=sites_en_lecture(request.user)
    ).first()
    if commande is None:
        raise Http404(MESSAGE_INCONNUE)
    return commande


def detail(commande_id: int) -> dict:
    """La commande et, par ligne, commandé, livré, annulé, repris pour erreur et reste."""
    commande = avec_noms(Commande.objects).get(pk=commande_id)
    livre = sommes_livrees(commande)
    annule = sommes_annulees(commande)
    repris = sommes_reprises(commande)
    lignes = []
    for ligne in commande.lignes.select_related("article", "site").order_by("pk"):
        lignes.append(
            {
                "id": ligne.pk,
                "site_id": ligne.site_id,
                "site_code": ligne.site.code,
                "site_nom": ligne.site.nom,
                "article_id": ligne.article_id,
                "article_code": ligne.article.code,
                "article_nom": ligne.article.nom,
                "unite": ligne.article.unite_id,
                "quantite": ligne.quantite,
                "livre": livre[ligne.pk],
                "annule": annule[ligne.pk],
                "repris": repris[ligne.pk],
                "reste": reste_a_livrer(
                    commande=ligne.quantite,
                    livre=livre[ligne.pk],
                    repris_pour_erreur=repris[ligne.pk],
                    annule=annule[ligne.pk],
                ),
            }
        )
    sortie = CommandeDeBase.from_orm(commande).dict()
    sortie["lignes"] = lignes
    return sortie


class FiltresCommandes(Periode, Pagination):
    """`depuis`, `jusqua` : la date réelle de la commande, comme les rapports (T212)."""

    magasin: int | None = None
    client: int | None = None
    etat: Literal["ouvertes", "soldees", "toutes"] = "toutes"
    numero: str | None = Field(None, max_length=30)  # « CMD-42 » ou « 42 » (ADR 0018)
    reference: str | None = Field(None, max_length=50)  # un morceau, sans casse (ADR 0019)
    livraison: Literal["jamais", "partielle"] | None = None  # A-31, sur le livré réel
    tri: TriCommandes | None = None
    sens: Sens | None = None


def comptes_des_lignes(lignes, commandes: list[int]) -> dict[int, dict]:
    """Par commande : ses lignes, celles qui restent à livrer et celles qui ont du livré réel,
    en une requête ; `lignes` porte les cumuls des rapports (`lignes_lisibles`)."""
    comptes = (
        lignes.filter(commande_id__in=commandes)
        .order_by()
        .values("commande_id")
        .annotate(
            nombre_lignes=Count("id"),
            lignes_a_livrer=Count("id", filter=Q(reste__gt=0)),
            lignes_livrees=Count("id", filter=Q(livre__gt=0)),
        )
    )
    return {compte["commande_id"]: compte for compte in comptes}


@router.get(
    "/commandes",
    auth=porte(site=PERIMETRE),
    response={200: PageCommandes, **ERREURS},
    operation_id="lister_commandes",
    summary=(
        "Commandes lues, récentes d'abord (ouvertes : anciennes d'abord) ; par magasin, client, "
        "état, numéro, référence, livraison, période ; tri par date, client ou numéro"
    ),
)
def lister_commandes(request, filtres: Query[FiltresCommandes]):
    requete = avec_noms(
        Commande.objects.filter(magasin__in=sites_en_lecture(request.user))
    ).annotate(client_quartier=F("client__quartier"))
    lignes = lignes_lisibles(request.user)  # le même périmètre, avec les cumuls des rapports
    if filtres.magasin is not None:
        requete = requete.filter(magasin_id=filtres.magasin)
    if filtres.client is not None:
        requete = requete.filter(client_id=filtres.client)
    if filtres.numero is not None:  # dans le périmètre lu, comme le reste de la liste
        requete = requete.filter(pk=cle_de_commande(filtres.numero))
    if filtres.reference is not None and filtres.reference.strip():
        requete = requete.filter(reference__icontains=filtres.reference.strip())
    if filtres.etat == "ouvertes":
        requete = requete.filter(soldee_le__isnull=True)
    elif filtres.etat == "soldees":
        requete = requete.filter(soldee_le__isnull=False)
    if filtres.depuis is not None or filtres.jusqua is not None:
        depuis, jusqua = periode(filtres)  # refuse une période inversée ; sans borne, rien
        if depuis is not None:
            requete = requete.filter(date_reelle__gte=debut(depuis))
        if jusqua is not None:
            requete = requete.filter(date_reelle__lt=fin(jusqua))
    if filtres.livraison is not None:
        livree = Exists(lignes.filter(commande=OuterRef("pk"), livre__gt=0))
        if filtres.livraison == "jamais":
            requete = requete.filter(~livree)
        else:  # du livré réel, et encore à livrer : soldée, elle ne l'est plus « en partie »
            requete = requete.filter(livree, soldee_le__isnull=True)
    ordre = ORDRE_DES_OUVERTES if filtres.etat == "ouvertes" else ORDRE
    page = paginer(ordonner(requete, ordre, filtres.tri, filtres.sens), filtres)
    comptes = comptes_des_lignes(lignes, [commande.pk for commande in page["elements"]])
    for commande in page["elements"]:
        compte = comptes.get(commande.pk, {})
        commande.nombre_lignes = compte.get("nombre_lignes", 0)
        commande.lignes_a_livrer = compte.get("lignes_a_livrer", 0)
        commande.livraison_commencee = compte.get("lignes_livrees", 0) > 0
    applique = reglage(ordre, filtres.tri, filtres.sens, None)
    return {**page, "tri": applique["tri"], "sens": applique["sens"]}


@router.get(
    "/commandes/{commande_id}.pdf",
    auth=porte(site=OBJET),
    response={404: Erreur, **ERREURS},
    openapi_extra=FICHIER_PDF,
    operation_id="fiche_commande_pdf",
    summary="Fiche de commande en PDF, en A4 ou en A5",
)
def fiche_commande_pdf(request, commande_id: int, format: Format = "a4"):
    return commande_pdf(detail(commande_lue(request, commande_id).pk), format)


@router.get(
    "/commandes/{commande_id}",
    auth=porte(site=OBJET),
    response={200: CommandeDetail, 404: Erreur, **ERREURS},
    operation_id="lire_commande",
    summary="Une commande et le reste à livrer de chaque ligne",
)
def lire_commande(request, commande_id: int):
    return detail(commande_lue(request, commande_id).pk)


# Création et modification


class CommandeCreation(Saisie):
    client: int
    magasin: int
    date_reelle: datetime | None = None
    reference: StrictStr | None = None  # ADR 0019 : vide ou absente, aucune référence
    lignes: list[LigneDeCommande]
    livrer_maintenant: bool = False  # A-16 : livrée dans le même geste, depuis les sites des lignes


class CommandeCreee(CommandeDetail):
    """La commande créée et, si elle a été livrée dans le même geste, ses livraisons (A-16)."""

    livraisons: list[LivraisonSortie]


class ReferenceModification(Saisie):
    reference: StrictStr | None  # obligatoire : `null` ou « » l'efface (ADR 0019)


class LigneAjout(LigneDeCommande):
    pass


class SiteDeLigne(Saisie):
    vers: int  # le site où la ligne passe : le magasin ou l'un de ses dépôts


class QuantiteModification(Saisie):
    quantite: str = Quantite


@router.post(
    "/commandes",
    auth=porte("commandes.saisir_commande", site="magasin"),
    response={201: CommandeCreee, **ECRITURE},
    operation_id="creer_commande",
    summary="Crée une commande, livrée dans le même geste si demandé (Idempotency-Key)",
)
def creer(request, saisie: CommandeCreation):
    """Avec `livrer_maintenant`, la commande se livre depuis les sites de ses lignes dans la
    même transaction et sous la même clé : un refus de ligne n'écrit rien (A-16, T660 à
    T663) ; un stock qui ne suffit pas ne refuse plus rien, il est dit sur les lignes des
    livraisons (ADR 0027, A-30). Sans lui, la commande s'enregistre seule."""
    cle = lire_cle(request)
    faite = creer_et_livrer(
        request.user,
        client=saisie.client,
        magasin=saisie.magasin,
        **dater(saisie.date_reelle),
        cle=cle,
        lignes=[
            LigneDemandee(article=ligne.article, quantite=ligne.quantite, site=ligne.site)
            for ligne in saisie.lignes
        ],
        reference=saisie.reference,
        livrer_maintenant=saisie.livrer_maintenant,
    )
    sortie = detail(faite.commande.pk)
    negatifs = stocks_negatifs(faite.stocks)  # A-30, vides au rejeu (T1063)
    sortie["livraisons"] = [sortie_de_livraison(x, negatifs) for x in faite.livraisons]
    return Status(201, sortie)


@router.patch(
    "/commandes/{commande_id}",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={200: CommandeDetail, **ECRITURE},
    operation_id="changer_reference",
    summary="Pose, change ou efface la référence ; figée : superutilisateur seul (403 sinon)",
)
def changer_la_reference(request, commande_id: int, saisie: ReferenceModification):
    commande = commande_lue(request, commande_id)
    changer_reference(request.user, commande.pk, saisie.reference)
    return detail(commande.pk)


@router.post(
    "/commandes/{commande_id}/lignes",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={201: CommandeDetail, **ECRITURE},
    operation_id="ajouter_ligne",
    summary="Ajoute un article, à un site, à une commande non figée",
)
def ajouter(request, commande_id: int, saisie: LigneAjout):
    commande = commande_lue(request, commande_id)
    ajouter_ligne(
        request.user,
        commande.pk,
        article=saisie.article,
        quantite=saisie.quantite,
        site=saisie.site,
    )
    return Status(201, detail(commande.pk))


@router.patch(
    "/commandes/{commande_id}/lignes/{article_id}",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={200: CommandeDetail, **ECRITURE},
    operation_id="changer_quantite",
    summary="Change la quantité d'une ligne (article, ?site=) d'une commande non figée",
)
def changer(
    request,
    commande_id: int,
    article_id: int,
    saisie: QuantiteModification,
    site: int | None = None,
):
    commande = commande_lue(request, commande_id)
    changer_quantite(
        request.user, commande.pk, article=article_id, quantite=saisie.quantite, site=site
    )
    return detail(commande.pk)


@router.post(
    "/commandes/{commande_id}/lignes/{article_id}/site",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={200: CommandeDetail, **ECRITURE},
    operation_id="changer_site_de_ligne",
    summary="Déplace une ligne (article, ?site=) vers un autre site d'une commande non figée",
)
def changer_le_site(
    request, commande_id: int, article_id: int, saisie: SiteDeLigne, site: int | None = None
):
    commande = commande_lue(request, commande_id)
    changer_site(request.user, commande.pk, article=article_id, vers=saisie.vers, site=site)
    return detail(commande.pk)


@router.post(
    "/commandes/{commande_id}/lignes/{article_id}/retrait",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={200: CommandeDetail, **ECRITURE},
    operation_id="retirer_ligne",
    summary="Retire une ligne (article, ?site=) d'une commande non figée, jamais la dernière",
)
def retirer(request, commande_id: int, article_id: int, site: int | None = None):
    commande = commande_lue(request, commande_id)
    retirer_ligne(request.user, commande.pk, article=article_id, site=site)
    return detail(commande.pk)


# Livraison et annulation


class LivraisonSaisie(Saisie):
    site: int
    date_reelle: datetime | None = None
    lignes: list[LigneSaisie]


class AnnulationSaisie(Saisie):
    cause: Literal["rupture", "client", "erreur"]
    motif: str = Field(min_length=1, max_length=500)
    date_reelle: datetime | None = None
    lignes: list[LigneDeCommande] | None = None  # `site` : la ligne (article, site) annulée
    toute_la_commande: bool = False


def lignes_du_geste(geste, negatifs: Negatifs | None = None) -> list[dict]:
    """Les lignes d'une livraison ou d'une annulation ; `negatifs` (A-30) : les stocks
    négatifs que la livraison vient d'écrire, lus sur le site de son opération."""
    negatifs = negatifs or {}
    site_id = geste.operation.site_id if negatifs else None  # sans requête de plus sinon
    return [
        {
            "article_id": ligne.ligne_commande.article_id,
            "site_id": ligne.ligne_commande.site_id,
            "site_code": ligne.ligne_commande.site.code,
            "quantite": ligne.quantite,
            "stock_negatif": stock_negatif(negatifs, site_id, ligne.ligne_commande.article_id),
        }
        for ligne in geste.lignes.select_related("ligne_commande__site").order_by("pk")
    ]


@router.post(
    "/commandes/{commande_id}/livraisons",
    auth=porte("commandes.livrer", site=OBJET),
    response={201: LivraisonSortie, **ECRITURE},
    operation_id="livrer",
    summary="Livre des lignes d'une commande (en-tête Idempotency-Key)",
)
def livrer_commande(request, commande_id: int, saisie: LivraisonSaisie):
    cle = lire_cle(request)
    commande = commande_lue(request, commande_id)
    faite = livrer(
        request.user,
        commande.pk,
        site=saisie.site,
        **dater(saisie.date_reelle),
        cle=cle,
        lignes=paires(saisie.lignes),
    )
    return Status(201, sortie_de_livraison(faite.livraison, stocks_negatifs(faite.stocks)))


def sortie_de_livraison(livraison: Livraison, negatifs: Negatifs | None = None) -> dict:
    operation = livraison.operation
    return {
        "id": livraison.pk,
        "numero": numero_operation(operation.nature, operation.pk),
        "commande_id": livraison.commande_id,
        "commande_numero": numero_commande(livraison.commande_id),
        "operation_id": operation.pk,
        "site_id": operation.site_id,
        "site_code": operation.site.code,
        "site_nom": operation.site.nom,
        "date_reelle": operation.date_reelle,
        "lignes": lignes_du_geste(livraison, negatifs),
        **liens_de_remplacement(operation),
    }


class EnvoiDeLivraison(Saisie):
    site: int
    lignes: list[LigneSaisie]


class LigneALivrer(Saisie):
    article: int
    site: int  # le site de la ligne de commande servie (ADR 0022)
    quantite: str = Quantite
    depuis: int | None = None  # d'où part la marchandise ; absent : le site de la ligne


class LivraisonSitesSaisie(Saisie):
    """Soit `lignes` (ADR 0022 : chaque ligne part de son site), soit `envois` (forme d'A-13,
    un envoi par site de départ, gardée jusqu'à E-24) : exactement l'un des deux (T641)."""

    date_reelle: datetime | None = None
    envois: list[EnvoiDeLivraison] | None = None
    lignes: list[LigneALivrer] | None = None
    motif: StrictStr | None = Field(None, max_length=500)  # exigé pour un autre site (ADR 0022)


def envois_des_lignes(lignes: list[LigneALivrer]) -> tuple[list, list[int]]:
    """Les lignes à livrer regroupées par site de départ, dans l'ordre d'apparition, et le
    rang d'origine de chaque ligne regroupée (pour redire un refus dans l'ordre saisi)."""
    groupes: dict[int, list[tuple[int, LigneALivrer]]] = {}
    for rang, ligne in enumerate(lignes, start=1):
        depart = ligne.site if ligne.depuis is None else ligne.depuis
        groupes.setdefault(depart, []).append((rang, ligne))
    envois = [
        (depart, [(ligne.article, ligne.quantite, ligne.site) for _, ligne in groupe])
        for depart, groupe in groupes.items()
    ]
    rangs = [rang for groupe in groupes.values() for rang, _ in groupe]
    return envois, rangs


@router.post(
    "/commandes/{commande_id}/livraisons/sites",
    auth=porte("commandes.livrer", site=OBJET),
    response={201: LivraisonsSortie, **ECRITURE},
    operation_id="livrer_depuis_sites",
    summary="Livre une commande depuis le magasin et ses entrepôts en un geste (Idempotency-Key)",
)
def livrer_sites(request, commande_id: int, saisie: LivraisonSitesSaisie):
    """Une `Livraison` par site, dans une transaction (ADR 0015) ; un refus dit chaque
    ligne refusée avec son rang dans le geste et son site, tous sites réunis (T360)."""
    cle = lire_cle(request)
    commande = commande_lue(request, commande_id)
    if (saisie.envois is None) == (saisie.lignes is None):
        raise RefusMetier("Une livraison porte soit des « lignes », soit des « envois » (T641).")
    rangs = None
    if saisie.lignes is not None:
        envois, rangs = envois_des_lignes(saisie.lignes)
    else:
        envois = [(envoi.site, paires(envoi.lignes)) for envoi in saisie.envois]
    try:
        faites = livrer_depuis_sites(
            request.user,
            commande.pk,
            **dater(saisie.date_reelle),
            cle=cle,
            envois=envois,
            motif=saisie.motif,
        )
    except RefusMetier as refus:
        if rangs is None or not refus.details.get("lignes"):
            raise
        raise remettre_les_rangs(refus, rangs) from None
    if any(x.commande_id != commande.pk for x in faites.livraisons):
        raise CleDejaUtilisee()  # la clé du geste d'une autre commande (T202, T362)
    negatifs = stocks_negatifs(faites.stocks)  # A-30, vides au rejeu (T1063)
    return Status(
        201, {"livraisons": [sortie_de_livraison(x, negatifs) for x in faites.livraisons]}
    )


# Emplacements d'un article (A-13)


class Emplacement(Schema):
    site_id: int
    site_code: str
    site_nom: str
    nature: str  # « magasin » ou « depot »
    article_id: int
    quantite: Decimal  # stock présent (`Solde`), zéro sans solde ; rien n'est réservé


class FiltreEmplacements(Schema):
    article: list[int] = Field(min_length=1, max_length=200)


@router.get(
    "/magasins/{magasin_id}/emplacements",
    auth=porte("commandes.saisir_commande", site="magasin_id"),
    response={200: list[Emplacement], **ERREURS},
    operation_id="emplacements_des_articles",
    summary=(
        "Sites qui ont du stock des articles : le magasin s'il vend son stock (toujours), ses "
        "entrepôts s'ils en ont, sinon le seul entrepôt d'un magasin qui ne vend pas son stock"
    ),
)
def emplacements(request, magasin_id: int, filtre: Query[FiltreEmplacements]):
    """Où se trouvent les articles demandés dans le magasin et ses entrepôts non archivés
    (ADR 0015, 0022, 0023) : par article, le magasin toujours (même à zéro) s'il vend son
    propre stock, jamais sinon ; un entrepôt s'il en a en stock présent ; et, pour un magasin
    qui ne vend pas son stock, quand aucun entrepôt n'a l'article, son site par défaut (son
    seul entrepôt) à zéro (T807). Lecture seule, rien n'est réservé. Magasin hors de la
    lecture : 403."""
    magasin = (
        sites_en_lecture(request.user).filter(pk=magasin_id, nature=Site.Nature.MAGASIN).first()
    )
    if magasin is None:
        raise SiteNonAutorise()
    articles = set(filtre.article)
    if Article.objects.filter(pk__in=articles).count() != len(articles):
        raise RefusMetier("Article inconnu.")
    sites = list(
        Site.objects.filter(
            Q(pk=magasin_id) | Q(magasin_id=magasin_id, nature=Site.Nature.DEPOT),
            archive=False,
        ).order_by("-nature", "code")  # « magasin » d'abord, puis ses dépôts
    )
    if magasin.vend_son_stock is False:
        sites = [site for site in sites if site.pk != magasin_id]
    try:
        defaut = site_par_defaut(
            magasin_id, magasin.vend_son_stock, [s.pk for s in sites if s.pk != magasin_id]
        )
    except RefusMetier:
        defaut = None  # plusieurs dépôts : l'écran fait choisir (« indiquez l'entrepôt »)
    soldes = {
        (site_id, article_id): quantite
        for site_id, article_id, quantite in Solde.objects.filter(
            site__in=sites, article_id__in=articles
        ).values_list("site_id", "article_id", "quantite")
    }
    rendus = []
    for article_id in sorted(articles):
        avec_stock = {
            site.pk for site in sites if soldes.get((site.pk, article_id), Decimal("0")) > 0
        }
        for site in sites:
            if site.pk == defaut or site.pk in avec_stock:
                rendus.append(
                    {
                        "site_id": site.pk,
                        "site_code": site.code,
                        "site_nom": site.nom,
                        "nature": site.nature,
                        "article_id": article_id,
                        "quantite": soldes.get((site.pk, article_id), Decimal("0.000")),
                    }
                )
    return rendus


@router.post(
    "/commandes/{commande_id}/annulations",
    auth=porte("commandes.annuler_non_livre", site=OBJET),
    response={201: AnnulationSortie, **ECRITURE},
    operation_id="annuler_non_livre",
    summary="Annule le non-livré de lignes ou de toute la commande (en-tête Idempotency-Key)",
)
def annuler(request, commande_id: int, saisie: AnnulationSaisie):
    cle = lire_cle(request)
    commande = commande_lue(request, commande_id)
    faite = annuler_non_livre(
        request.user,
        commande.pk,
        **dater(saisie.date_reelle),
        cle=cle,
        cause=saisie.cause,
        motif=saisie.motif,
        lignes=None
        if saisie.lignes is None
        else [(ligne.article, ligne.quantite, ligne.site) for ligne in saisie.lignes],
        toute_la_commande=saisie.toute_la_commande,
    )
    return Status(201, sortie_d_annulation(faite.annulation))


def sortie_d_annulation(annulation: Annulation) -> dict:
    operation = annulation.operation
    return {
        "id": annulation.pk,
        "numero": numero_operation(operation.nature, operation.pk),
        "commande_id": annulation.commande_id,
        "commande_numero": numero_commande(annulation.commande_id),
        "operation_id": operation.pk,
        "date_reelle": operation.date_reelle,
        "cause": annulation.cause,
        "motif": operation.motif,
        "lignes": lignes_du_geste(annulation),
        **liens_de_remplacement(operation),
    }


class PageAnnulations(Page):
    elements: list[AnnulationSortie]


@router.get(
    "/commandes/{commande_id}/annulations",
    auth=porte(site=OBJET),
    response={200: PageAnnulations, 404: Erreur, **ERREURS},
    operation_id="lister_annulations",
    summary="Annulations du non-livré d'une commande, avec leurs lignes et leurs liens",
)
def lister_annulations(request, commande_id: int, pagination: Query[Pagination]):
    """Toutes les annulations de la commande, remplacées comprises, comme les livraisons : une
    remplacée dit son remplaçant (`remplacee_par_id`), une corrigée ce qu'elle remplace (A-28).
    Même porte et même périmètre que la lecture des livraisons (404 hors du périmètre, T183)."""
    commande = commande_lue(request, commande_id)
    requete = (
        Annulation.objects.filter(commande=commande)
        .select_related("operation__remplace", "operation__remplacee_par")
        .order_by("operation__date_reelle", "pk")
    )
    page = paginer(requete, pagination)
    page["elements"] = [sortie_d_annulation(annulation) for annulation in page["elements"]]
    return page


# Retours (A-4)


class LigneLivree(Schema):
    site_id: int  # le site de la ligne de commande (ADR 0022), pas celui de la livraison
    site_code: str
    article_id: int
    article_code: str
    article_nom: str
    livre: Decimal
    retourne: Decimal  # causes « client » et « erreur_saisie » confondues (H13)
    retournable: Decimal  # livré − retourné


class RetourSortie(LiensDeRemplacement):
    id: int
    numero: str  # « RET-9 »
    livraison_id: int
    livraison_numero: str
    commande_id: int
    commande_numero: str
    operation_id: int
    site_id: int
    date_reelle: datetime
    cause: str
    motif: str
    lignes: list[LigneDuGeste]


class LivraisonDetail(LiensDeRemplacement):
    id: int
    numero: str  # « LIV-1234 »
    commande_id: int
    commande_numero: str
    operation_id: int
    site_id: int
    site_code: str  # A-13
    site_nom: str
    auteur: str
    date_reelle: datetime  # l'écran la propose pour une reprise (T117, T203)
    lignes: list[LigneLivree]
    # A-28 : les retours vivants, ceux que le remplacement de la livraison exige (T620) ;
    # facultatif dans le schéma, comme les liens (T922) : rien d'avant ne casse ; toujours
    # rendu, vide sans retour vivant.
    retours: list[RetourSortie] | None = None


class PageLivraisons(Page):
    elements: list[LivraisonDetail]


class RetourSaisie(Saisie):
    site: StrictInt
    cause: Literal["client", "erreur_saisie"]
    motif: StrictStr = Field(min_length=1, max_length=500)
    date_reelle: DateReelle = None  # absente : l'heure du serveur, reprise comprise (T203)
    lignes: list[LigneStricte]


def retours_vivants(livraison: Livraison):
    """Les retours d'une livraison qu'aucun autre ne remplace, par date réelle puis id : ceux
    que `retourne` additionne et que le remplacement de la livraison exige (T620, A-28)."""
    return (
        Retour.objects.filter(livraison=livraison, operation__remplacee_par__isnull=True)
        .select_related(
            "operation__remplace",
            "operation__remplacee_par",
            "livraison__operation",
        )
        .order_by("operation__date_reelle", "pk")
    )


def detailler_livraison(livraison: Livraison) -> dict:
    """Une livraison et, par ligne, livré, retourné (retours vivants) et retournable ; une
    livraison remplacée garde ses lignes mais ne reçoit plus de retour (T623) : son
    retournable est nul (A-18, T924). `retours` : ses retours vivants, avec leurs ids et leurs
    lignes (A-28) ; vide pour une livraison remplacée, dont les retours le sont aussi."""
    retourne = sommes_retournees(livraison)
    liens = liens_de_remplacement(livraison.operation)
    remplacee = liens["remplacee_par_id"] is not None
    lignes = livraison.lignes.select_related("ligne_commande__article", "ligne_commande__site")
    lignes = lignes.order_by("pk")
    return {
        **liens,
        "id": livraison.pk,
        "numero": numero_operation(livraison.operation.nature, livraison.operation_id),
        "commande_id": livraison.commande_id,
        "commande_numero": numero_commande(livraison.commande_id),
        "operation_id": livraison.operation_id,
        "site_id": livraison.operation.site_id,
        "site_code": livraison.operation.site.code,
        "site_nom": livraison.operation.site.nom,
        "auteur": livraison.operation.auteur.username,
        "date_reelle": livraison.operation.date_reelle,
        "lignes": [
            {
                "site_id": ligne.ligne_commande.site_id,
                "site_code": ligne.ligne_commande.site.code,
                "article_id": ligne.ligne_commande.article_id,
                "article_code": ligne.ligne_commande.article.code,
                "article_nom": ligne.ligne_commande.article.nom,
                "livre": ligne.quantite,
                "retourne": retourne[ligne.pk],
                "retournable": Decimal("0.000")
                if remplacee
                else ligne.quantite - retourne[ligne.pk],
            }
            for ligne in lignes
        ],
        "retours": [sortie_de_retour(retour) for retour in retours_vivants(livraison)],
    }


def livraison_lue(request, livraison_id: int) -> Livraison:
    """La livraison si l'utilisateur lit le magasin de sa commande ; sinon 404, comme une
    inconnue (T183)."""
    livraison = Livraison.objects.filter(
        pk=livraison_id, commande__magasin__in=sites_en_lecture(request.user)
    ).first()
    if livraison is None:
        raise Http404(MESSAGE_LIVRAISON_INCONNUE)
    return livraison


@router.get(
    "/commandes/{commande_id}/livraisons",
    auth=porte(site=OBJET),
    response={200: PageLivraisons, 404: Erreur, **ERREURS},
    operation_id="lister_livraisons",
    summary=(
        "Livraisons d'une commande, avec le livré, le retourné et le retournable par ligne, "
        "et leurs retours vivants"
    ),
)
def lister_livraisons(request, commande_id: int, pagination: Query[Pagination]):
    commande = commande_lue(request, commande_id)
    requete = (
        Livraison.objects.filter(commande=commande)
        .select_related(
            "operation__auteur",
            "operation__site",
            "operation__remplace",  # liens de remplacement (A-18)
            "operation__remplacee_par",
        )
        .order_by("operation__date_reelle", "pk")
    )
    page = paginer(requete, pagination)
    page["elements"] = [detailler_livraison(livraison) for livraison in page["elements"]]
    return page


@router.post(
    "/livraisons/{livraison_id}/retours",
    auth=porte(DROIT_RETOUR, site=OBJET),
    response={201: RetourSortie, **ECRITURE},
    operation_id="recevoir_retour",
    summary="Enregistre un retour de lignes d'une livraison (en-tête Idempotency-Key)",
)
def retourner(request, livraison_id: int, saisie: RetourSaisie):
    cle = lire_cle(request)
    livraison = livraison_lue(request, livraison_id)
    fait = recevoir_retour(
        request.user,
        livraison.pk,
        site=saisie.site,
        **dater(saisie.date_reelle),
        cle=cle,
        cause=saisie.cause,
        motif=saisie.motif,
        lignes=paires(saisie.lignes),
    )
    retour: Retour = fait.retour
    if retour.livraison_id != livraison.pk:
        raise CleDejaUtilisee()  # la clé du retour d'une autre livraison (T202)
    return Status(201, sortie_de_retour(retour, stocks_negatifs(fait.stocks)))


def sortie_de_retour(retour: Retour, negatifs: Negatifs | None = None) -> dict:
    """Un retour ; `negatifs` (A-30) : les stocks négatifs qu'il vient d'écrire (il rend du
    stock, mais un stock très négatif peut le rester), lus sur le site de son opération."""
    negatifs = negatifs or {}
    operation = retour.operation
    livraison = retour.livraison
    return {
        "id": retour.pk,
        "numero": numero_operation(operation.nature, operation.pk),
        "livraison_id": retour.livraison_id,
        "livraison_numero": numero_operation(livraison.operation.nature, livraison.pk),
        "commande_id": livraison.commande_id,
        "commande_numero": numero_commande(livraison.commande_id),
        "operation_id": operation.pk,
        "site_id": operation.site_id,
        "date_reelle": operation.date_reelle,
        "cause": retour.cause,
        "motif": operation.motif,
        "lignes": [
            {
                "article_id": ligne.ligne_livraison.ligne_commande.article_id,
                "site_id": ligne.ligne_livraison.ligne_commande.site_id,
                "site_code": ligne.ligne_livraison.ligne_commande.site.code,
                "quantite": ligne.quantite,
                "stock_negatif": stock_negatif(
                    negatifs, operation.site_id, ligne.ligne_livraison.ligne_commande.article_id
                ),
            }
            for ligne in retour.lignes.select_related(
                "ligne_livraison__ligne_commande__site"
            ).order_by("pk")
        ],
        **liens_de_remplacement(operation),
    }
