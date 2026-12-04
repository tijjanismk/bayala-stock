"""Geste « retour » : marchandise rendue, rattachée à une livraison, remise en stock du
site qui a livré, le magasin ou l'un de ses dépôts (M-9 ; H13, H32, H42, B12 ; ADR 0003,
0007, 0008, 0016).

Ordre (T116, comme `livrer`, T100, et `annuler_non_livre`, T105) :
1. clé déjà connue (`stock.gestes.rejeu`, nature `retour`) : même auteur, le retour est
   rendu sans rien écrire ; autre auteur ou autre nature, `CleDejaUtilisee` (ADR 0007) ;
2. droit `commandes.recevoir_retour` (`RefusMetier` avec `details["droit"]`, T77) ;
   cause connue (`client`, `erreur_saisie` ; la base le refuse aussi, B12) ; motif non
   vide (H13) ; lignes, paires (id de l'article, quantité) lues par
   `stock.gestes.lire_lignes` (au moins une ; l'article désigne la ligne de livraison,
   unique par livraison : un seul site, T120, ADR 0022) ;
3. dans une seule transaction :
   - livraison lue (insertion seule : elle ne change pas), puis `verrouiller_commande`
     sur sa commande (FOR UPDATE en premier, puis périmètre du magasin : ADR 0008, B10) ;
     la clé relue sous ce verrou ;
   - livraison pas remplacée (M-19, ADR 0020) : le retour se rattache à la livraison corrigée ;
   - site saisi = site de la livraison (H32, T120) ; pas daté avant sa livraison (B7,
     H45) ;
   - chaque ligne (`lignes_dans_la_livraison`) : article de la livraison, article non
     archivé (T56), quantité au plus livré − déjà retourné, causes confondues (H13), lu
     sous le verrou ; refus réunis à la forme de T74 ;
   - reprise pour erreur (`erreur_saisie`) : le client verrouillé `FOR SHARE` (un
     archivage simultané attend, puis voit la commande rouverte, T83), refusée s'il est
     archivé (H57) ; ordre global : commande, client, puis sites, articles, soldes ;
   - un seul appel à `enregistrer_operation` (nature `retour`, site = celui de la
     livraison, +q par ligne, motif), qui juge date, périmètre et archivage ; le
     périmètre est celui de la livraison : le magasin ou l'un de ses dépôts (ADR 0016) ;
   - détail `Retour` et `LigneRetour`, puis `figer_et_solder` : une reprise rouvre le
     reste et remet `soldee_le` à nulle (B12, T33) ; un retour `client` ne change rien.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.db import connection, transaction

from metier.commandes import (
    controler_cause_retour,
    controler_client_pour_reprise,
    controler_site_du_retour,
)
from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from metier.quantites import lire_quantite
from referentiels.models import Client, Site
from stock.gestes import exiger_droit, lire_lignes, rejeu
from stock.models import Nature, Operation
from stock.services import Enregistrement, Ligne, StockApres, enregistrer_operation

from .models import Commande, LigneRetour, Livraison, Retour
from .services import figer_et_solder, lignes_dans_la_livraison, verrouiller_commande

DROIT = "commandes.recevoir_retour"
GESTE = "d'enregistrer un retour"


@dataclass(frozen=True)
class RetourFait:
    """Ce que rend le geste : le retour relu en base (son opération en `retour.operation`),
    et s'il existait déjà (rejeu de la clé)."""

    retour: Retour
    deja_enregistree: bool
    stocks: tuple[StockApres, ...] = ()  # A-30 : constat du service, vide au rejeu


def recevoir_retour(
    utilisateur,
    livraison: Livraison | int,
    *,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    cause: str,
    motif: str,
    lignes: Iterable[tuple[object, object]],
    maintenant: datetime | None = None,
) -> RetourFait:
    """Enregistre le retour de lignes d'une livraison, ou lève l'erreur qui dit pourquoi.

    Erreurs : `RefusMetier` (droit absent : `details["droit"]` ; lignes refusées :
    `details["lignes"]`), `SiteNonAutorise` (403), `CleDejaUtilisee` (409).
    """
    deja = rejeu(utilisateur, cle, Nature.RETOUR)
    if deja is not None:
        return _relu(deja)
    exiger_droit(utilisateur, DROIT, GESTE)
    cause = controler_cause_retour(cause)
    if not isinstance(motif, str) or not motif.strip():
        raise RefusMetier("Un retour porte un motif (H13).")
    site_id = site.pk if isinstance(site, Site) else site
    if not isinstance(site_id, int) or isinstance(site_id, bool):
        site_id = None  # jamais égal au site de la livraison : refusé sous le verrou
    lues = lire_lignes(lignes, lire_quantite, "Un retour porte au moins un article.", site_id)

    with transaction.atomic():
        livraison = _livraison(livraison)
        commande = verrouiller_commande(utilisateur, livraison.commande_id)
        deja = rejeu(utilisateur, cle, Nature.RETOUR)
        if deja is not None:
            return _relu(deja)
        operation = livraison.operation
        remplacante = Operation.objects.filter(remplace=operation).first()
        if remplacante is not None:  # M-19 : comme `recevoir_transfert` pour un envoi remplacé
            raise RefusMetier(
                f"{numero_operation(operation.nature, operation.pk)} est remplacée par "
                f"{numero_operation(remplacante.nature, remplacante.pk)} : le retour se "
                "rattache à la livraison corrigée (ADR 0020).",
                remplace_par=remplacante.pk,
            )
        controler_site_du_retour(site_id, operation.site_id, str(operation.site))
        controler_ordre(date_reelle, operation.date_reelle, geste="retour", parent="livraison")
        rendues = lignes_dans_la_livraison(livraison, lues)
        if cause == Retour.Cause.ERREUR_SAISIE:
            _verrouiller_client(commande)

        enregistrement = enregistrer_operation(
            utilisateur,
            nature=Nature.RETOUR,
            site=operation.site_id,
            date_reelle=date_reelle,
            cle=cle,
            lignes=[
                Ligne(article=ligne.ligne_commande.article_id, quantite=q) for ligne, q in rendues
            ],
            motif=motif.strip(),
            maintenant=maintenant,
            magasin_de_la_commande=commande.magasin_id,  # dépôt de la livraison (ADR 0016)
        )
        if enregistrement.deja_enregistree:  # même clé en même temps pour une autre commande
            return _relu(enregistrement)

        retour = Retour.objects.create(
            operation=enregistrement.operation, livraison=livraison, cause=cause
        )
        LigneRetour.objects.bulk_create(
            LigneRetour(retour=retour, ligne_livraison=ligne, quantite=q) for ligne, q in rendues
        )
        figer_et_solder(commande, maintenant=maintenant)
        return RetourFait(
            Retour.objects.get(pk=retour.pk), deja_enregistree=False, stocks=enregistrement.stocks
        )


def _livraison(livraison: Livraison | int) -> Livraison:
    """La livraison et son opération ; « Livraison inconnue. » sinon (id mal formé compris).
    Lue sans verrou : insertion seule, elle ne change jamais (ADR 0003)."""
    livraison_id = livraison.pk if isinstance(livraison, Livraison) else livraison
    if not isinstance(livraison_id, int) or isinstance(livraison_id, bool):
        raise RefusMetier("Livraison inconnue.")
    trouvee = Livraison.objects.select_related("operation__site").filter(pk=livraison_id).first()
    if trouvee is None:
        raise RefusMetier("Livraison inconnue.")
    return trouvee


def _verrouiller_client(commande: Commande) -> None:
    """Reprise : client en `FOR SHARE` (après la commande, avant le service), relu, refusé
    s'il est archivé (H57). Sans ce verrou, un archivage simultané du client ne verrait pas
    la commande rouverte, non encore validée, et passerait (T83, B3)."""
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT id FROM referentiels_client WHERE id = %s FOR SHARE", [commande.client_id]
        )
    client = Client.objects.get(pk=commande.client_id)
    controler_client_pour_reprise(client.archive, str(client))


def _relu(enregistrement: Enregistrement) -> RetourFait:
    return RetourFait(Retour.objects.get(operation=enregistrement.operation), deja_enregistree=True)
