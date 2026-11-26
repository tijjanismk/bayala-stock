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
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from django.db.models import F
from django.http import Http404
from django.utils import timezone
from ninja import Field, Query, Router, Schema, Status

from comptes.perimetre import sites_en_lecture
from comptes.portes import OBJET, PERIMETRE, porte
from config.erreurs import Erreur
from config.idempotence import lire_cle
from config.pagination import Page, Pagination, paginer
from metier.commandes import reste_a_livrer

from .annulations import annuler_non_livre
from .livraisons import livrer
from .models import Annulation, Commande, Livraison
from .services import (
    LigneDemandee,
    ajouter_ligne,
    changer_quantite,
    creer_commande,
    retirer_ligne,
    sommes_annulees,
    sommes_livrees,
    sommes_reprises,
)

router = Router(tags=["commandes"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
ECRITURE = {400: Erreur, 404: Erreur, 409: Erreur, **ERREURS}
MESSAGE_INCONNUE = "Commande inconnue."

Quantite = Field(min_length=1, max_length=30, description="Chaîne décimale, « 12.5 »")


class Saisie(Schema):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}


class LigneSaisie(Saisie):
    article: int
    quantite: str = Quantite


def paires(lignes: list[LigneSaisie]) -> list[tuple[int, str]]:
    return [(ligne.article, ligne.quantite) for ligne in lignes]


def maintenant_si_absente(date_reelle: datetime | None) -> datetime:
    return date_reelle if date_reelle is not None else timezone.now()


# Sorties


class CommandeResume(Schema):
    id: int
    client_id: int
    client_nom: str
    magasin_id: int
    magasin_code: str
    magasin_nom: str
    date_reelle: datetime
    date_saisie: datetime
    figee_le: datetime | None
    soldee_le: datetime | None


class LigneDetail(Schema):
    article_id: int
    article_code: str
    article_nom: str
    unite: str
    quantite: Decimal
    livre: Decimal
    annule: Decimal
    repris: Decimal
    reste: Decimal


class CommandeDetail(CommandeResume):
    lignes: list[LigneDetail]


class PageCommandes(Page):
    elements: list[CommandeResume]


class LigneDuGeste(Schema):
    article_id: int
    quantite: Decimal


class LivraisonSortie(Schema):
    id: int
    commande_id: int
    operation_id: int
    site_id: int
    date_reelle: datetime
    lignes: list[LigneDuGeste]


class AnnulationSortie(Schema):
    id: int
    commande_id: int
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
    for ligne in commande.lignes.select_related("article").order_by("pk"):
        lignes.append(
            {
                "article_id": ligne.article_id,
                "article_code": ligne.article.code,
                "article_nom": ligne.article.nom,
                "unite": ligne.article.unite,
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
    sortie = CommandeResume.from_orm(commande).dict()
    sortie["lignes"] = lignes
    return sortie


class FiltresCommandes(Pagination):
    magasin: int | None = None
    client: int | None = None
    etat: Literal["ouvertes", "soldees", "toutes"] = "toutes"


@router.get(
    "/commandes",
    auth=porte(site=PERIMETRE),
    response={200: PageCommandes, **ERREURS},
    operation_id="lister_commandes",
    summary="Commandes des magasins lus, les plus récentes d'abord ; par magasin, client, état",
)
def lister_commandes(request, filtres: Query[FiltresCommandes]):
    requete = avec_noms(
        Commande.objects.filter(magasin__in=sites_en_lecture(request.user))
    ).order_by("-date_reelle", "-pk")
    if filtres.magasin is not None:
        requete = requete.filter(magasin_id=filtres.magasin)
    if filtres.client is not None:
        requete = requete.filter(client_id=filtres.client)
    if filtres.etat == "ouvertes":
        requete = requete.filter(soldee_le__isnull=True)
    elif filtres.etat == "soldees":
        requete = requete.filter(soldee_le__isnull=False)
    return paginer(requete, filtres)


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
    lignes: list[LigneSaisie]


class LigneAjout(Saisie):
    article: int
    quantite: str = Quantite


class QuantiteModification(Saisie):
    quantite: str = Quantite


@router.post(
    "/commandes",
    auth=porte("commandes.saisir_commande", site="magasin"),
    response={201: CommandeDetail, **ECRITURE},
    operation_id="creer_commande",
    summary="Crée une commande (en-tête Idempotency-Key)",
)
def creer(request, saisie: CommandeCreation):
    cle = lire_cle(request)
    creation = creer_commande(
        request.user,
        client=saisie.client,
        magasin=saisie.magasin,
        date_reelle=maintenant_si_absente(saisie.date_reelle),
        cle=cle,
        lignes=[LigneDemandee(article=a, quantite=q) for a, q in paires(saisie.lignes)],
    )
    return Status(201, detail(creation.commande.pk))


@router.post(
    "/commandes/{commande_id}/lignes",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={201: CommandeDetail, **ECRITURE},
    operation_id="ajouter_ligne",
    summary="Ajoute un article à une commande non figée",
)
def ajouter(request, commande_id: int, saisie: LigneAjout):
    commande = commande_lue(request, commande_id)
    ajouter_ligne(request.user, commande.pk, article=saisie.article, quantite=saisie.quantite)
    return Status(201, detail(commande.pk))


@router.patch(
    "/commandes/{commande_id}/lignes/{article_id}",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={200: CommandeDetail, **ECRITURE},
    operation_id="changer_quantite",
    summary="Change la quantité d'une ligne d'une commande non figée",
)
def changer(request, commande_id: int, article_id: int, saisie: QuantiteModification):
    commande = commande_lue(request, commande_id)
    changer_quantite(request.user, commande.pk, article=article_id, quantite=saisie.quantite)
    return detail(commande.pk)


@router.post(
    "/commandes/{commande_id}/lignes/{article_id}/retrait",
    auth=porte("commandes.saisir_commande", site=OBJET),
    response={200: CommandeDetail, **ECRITURE},
    operation_id="retirer_ligne",
    summary="Retire une ligne d'une commande non figée, jamais la dernière",
)
def retirer(request, commande_id: int, article_id: int):
    commande = commande_lue(request, commande_id)
    retirer_ligne(request.user, commande.pk, article=article_id)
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
    lignes: list[LigneSaisie] | None = None
    toute_la_commande: bool = False


def lignes_du_geste(geste) -> list[dict]:
    return [
        {"article_id": ligne.ligne_commande.article_id, "quantite": ligne.quantite}
        for ligne in geste.lignes.select_related("ligne_commande").order_by("pk")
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
        date_reelle=maintenant_si_absente(saisie.date_reelle),
        cle=cle,
        lignes=paires(saisie.lignes),
    )
    livraison: Livraison = faite.livraison
    operation = livraison.operation
    return Status(
        201,
        {
            "id": livraison.pk,
            "commande_id": livraison.commande_id,
            "operation_id": operation.pk,
            "site_id": operation.site_id,
            "date_reelle": operation.date_reelle,
            "lignes": lignes_du_geste(livraison),
        },
    )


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
        date_reelle=maintenant_si_absente(saisie.date_reelle),
        cle=cle,
        cause=saisie.cause,
        motif=saisie.motif,
        lignes=None if saisie.lignes is None else paires(saisie.lignes),
        toute_la_commande=saisie.toute_la_commande,
    )
    annulation: Annulation = faite.annulation
    operation = annulation.operation
    return Status(
        201,
        {
            "id": annulation.pk,
            "commande_id": annulation.commande_id,
            "operation_id": operation.pk,
            "date_reelle": operation.date_reelle,
            "cause": annulation.cause,
            "motif": operation.motif,
            "lignes": lignes_du_geste(annulation),
        },
    )
