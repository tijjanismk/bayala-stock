"""Geste « annuler et remplacer » : entrée, correction, stock initial (ADR 0020, M-18).

Réservé au superutilisateur actif. Rien de validé ne change ni ne s'efface : le serveur
écrit, dans une seule transaction, la contre-passation de l'original (mêmes lignes, signes
inverses, date réelle de l'original, lien `annule`) et le document corrigé, de même nature,
passé par le service unique de M-3 (lien `remplace`). L'original reste lisible, relié à son
remplaçant (`remplacee_par`) ; il ne se remplace qu'une fois (index uniques).

Ordre (`stock/gestes.py` pour le reste) : superutilisateur ; clé UUID ; motif ; original
connu et de nature permise ; lignes du corrigé lues comme le geste de sa nature les lit
(entrée : positives ; correction : signées ; stock initial : un zéro est ignoré) ; puis,
dans une transaction : verrou de l'original (`FOR UPDATE`, avant les sites : ordre de
`CONTEXT.md`), clé déjà connue (le rejeu rend le remplacement tel quel, avant le refus
« déjà remplacé »), original pas encore remplacé, verrous des sites, articles et soldes des
deux écritures pris d'un coup, puis deux appels au service.

Qui passe d'abord (T47x) : le service juge chaque écriture seule. Passe en premier celle dont
les lignes sont toutes positives, qui ne peut pas être refusée, pour que l'autre soit jugée
sur l'état final : entrée et stock initial écrivent le corrigé d'abord, un original aux
lignes toutes négatives écrit la contre-passation d'abord. Sur une correction aux signes
mixtes aucun ordre n'est exact : le corrigé passe d'abord et peut être refusé à tort.
Depuis l'ADR 0027 (M-25), le stock ne refuse plus rien, même à une date passée : cet ordre
est gardé tel quel, et ne joue plus que sur les bornes du solde (`stock_apres_mouvement`).

La date réelle de chaque écriture est libre (aucun plafond d'antidatage, ADR 0020) ; le futur
reste refusé. Le corrigé prend par défaut la date, le site et la référence de l'original.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.db import connection, transaction
from django.utils import timezone

from metier.dates import controler_ordre, jour_a_bamako
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from metier.quantites import lire_quantite, lire_quantite_ou_zero, lire_quantite_signee
from referentiels.models import Site

from .gestes import lire_lignes, rejeu
from .models import Mouvement, Nature, Operation
from .services import (
    CleDejaUtilisee,
    Enregistrement,
    Ligne,
    StockApres,
    enregistrer_operation,
    verrouiller_ensemble,
)
from .stock_initial import _exiger_fichier_neuf, reference_du_fichier

NATURES_REMPLACABLES = (Nature.ENTREE, Nature.CORRECTION, Nature.STOCK_INITIAL)  # M-18 ;
# livraison, annulation, retour : `commandes/remplacement` (M-19) ;
# envoi et réception : `remplacement_transferts` (M-20).
LONGUEUR_REFERENCE = Operation._meta.get_field("reference").max_length
ESPACE_DES_CLES = uuid.UUID("2d7a5a53-9c1c-4f0e-9d0e-6b3b1d9e6a11")  # clé de la contre-passation


@dataclass(frozen=True)
class Remplacement:
    """Ce que rend le geste : les trois opérations relues en base, si le geste existait, et
    les constats du service dans l'ordre des écritures (A-30) ; vides au rejeu (T1063)."""

    original: Operation
    contre_passation: Operation
    corrige: Operation
    deja_enregistre: bool
    stocks: tuple[StockApres, ...] = ()


def cle_de_la_contre_passation(cle: UUID) -> UUID:
    """La clé de la contre-passation se déduit de celle du geste : un seul envoi, deux clés."""
    return uuid.uuid5(ESPACE_DES_CLES, str(cle))


def cle_derivee(cle: UUID, role: str) -> UUID:
    """Une autre clé du même geste, pour un transfert remplacé avec sa réception (M-20) : un
    seul envoi de l'écran, quatre clés (ADR 0007)."""
    return uuid.uuid5(ESPACE_DES_CLES, f"{cle}/{role}")


def lire_geste(utilisateur, cle: object, motif: object) -> str:
    """Les refus d'entrée communs à tout « annuler et remplacer » : superutilisateur actif,
    clé UUID, motif non vide (rendu sans espaces autour)."""
    if not (utilisateur.is_authenticated and utilisateur.is_active and utilisateur.is_superuser):
        raise RefusMetier(
            "Seul le superutilisateur annule et remplace un document validé (ADR 0020).",
            droit="superutilisateur",
        )
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")
    if not isinstance(motif, str) or not motif.strip():
        raise RefusMetier("Annuler et remplacer porte un motif.")
    return motif.strip()


def remplacer_document(
    utilisateur,
    *,
    original: Operation | int,
    cle: UUID,
    motif: str,
    lignes: Iterable[tuple[object, object]],
    site: Site | int | None = None,
    date_reelle: datetime | None = None,
    reference: str | None = None,
    nom_fichier: str | None = None,
    empreinte: str | None = None,
    motif_du_corrige: str | None = None,
    maintenant: datetime | None = None,
) -> Remplacement:
    """Remplace un document validé, ou lève `RefusMetier`, `SiteNonAutorise`, `CleDejaUtilisee`.

    `motif` : pourquoi on remplace, obligatoire ; écrit sur la contre-passation et, sauf
    `motif_du_corrige`, sur le corrigé. `site`, `date_reelle` : ceux de l'original par défaut ;
    le site d'un stock initial ne change pas. `reference` : celle de l'original par défaut
    (entrée) ; un stock initial donne `nom_fichier` et `empreinte`, comme son import.
    """
    motif = lire_geste(utilisateur, cle, motif)
    if motif_du_corrige is not None and not (
        isinstance(motif_du_corrige, str) and motif_du_corrige.strip()
    ):
        raise RefusMetier("Le motif du document corrigé est un texte non vide.")
    maintenant = maintenant or timezone.now()

    pk = getattr(original, "pk", original)
    lu = Operation.objects.filter(pk=pk).first() if est_id(pk) else None
    if lu is None:
        raise RefusMetier("Document inconnu.")
    exiger_remplacable(lu)
    site_id = getattr(site, "pk", site) if site is not None else lu.site_id
    if lu.nature == Nature.STOCK_INITIAL and site_id != lu.site_id:
        raise RefusMetier("Le stock initial remplacé reste celui du même site (H34).")

    corrige, rangs = _corrige_lu(lu, lignes, site_id, reference, nom_fichier, empreinte)
    motif_corrige = motif_du_corrige.strip() if motif_du_corrige else motif
    date_corrigee = date_reelle if date_reelle is not None else lu.date_reelle

    with transaction.atomic():
        lu = Operation.objects.select_for_update(of=("self",)).get(pk=lu.pk)
        deja = rejeu(utilisateur, cle, lu.nature)
        if deja is not None:
            return _rejeu(lu, deja.operation)
        exiger_non_remplace(lu)
        if lu.nature == Nature.STOCK_INITIAL:
            _verrouiller_site(lu.site_id)
            _exiger_fichier_neuf(corrige.reference, sauf_site=lu.site_id)
            _exiger_date_avant_les_gestes_du_site(lu.site_id, date_corrigee)

        contre = lignes_inverses(lu)
        verrouiller_ensemble(
            {lu.site_id, site_id} | {ligne.site for ligne in contre if ligne.site},
            {ligne.article for ligne in contre} | {ligne.article for ligne in corrige.lignes},
            {(lu.site_id, ligne.article) for ligne in contre}
            | {(site_id, ligne.article) for ligne in corrige.lignes},
        )
        contre_d_abord = all(ligne.quantite > 0 for ligne in contre) and not all(
            ligne.quantite > 0 for ligne in corrige.lignes
        )

        def ecrire_corrige() -> Enregistrement:
            return _ecrire_corrige(
                utilisateur,
                lu,
                cle,
                corrige,
                rangs,
                site_id,
                date_corrigee,
                motif_corrige,
                maintenant,
            )

        def ecrire_la_contre_passation() -> Enregistrement:
            return ecrire_contre(
                utilisateur, lu, cle_de_la_contre_passation(cle), contre, motif, maintenant
            )

        if contre_d_abord:
            contre_passation = ecrire_la_contre_passation()
            nouveau = ecrire_corrige()
            ecritures = (contre_passation, nouveau)  # constats dans l'ordre des écritures
        else:
            nouveau = ecrire_corrige()
            contre_passation = ecrire_la_contre_passation()
            ecritures = (nouveau, contre_passation)
    return Remplacement(
        lu,
        contre_passation.operation,
        nouveau.operation,
        deja_enregistre=False,
        stocks=tuple(stock for ecriture in ecritures for stock in ecriture.stocks),
    )


@dataclass(frozen=True)
class _Corrige:
    lignes: list[Ligne]
    reference: str


def est_id(valeur: object) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def exiger_remplacable(original: Operation) -> None:
    if original.nature == Nature.CONTRE_PASSATION:
        raise RefusMetier("Une contre-passation ne se remplace pas : elle défait l'original.")
    if original.nature in (Nature.ENVOI, Nature.RECEPTION):
        raise RefusMetier(
            f"« {Nature(original.nature).label} » ne se remplace pas par ce geste : un envoi et "
            "sa réception se remplacent par le geste des transferts (M-20)."
        )
    if original.nature in (Nature.LIVRAISON, Nature.ANNULATION, Nature.RETOUR):
        raise RefusMetier(
            f"« {Nature(original.nature).label} » ne se remplace pas par ce geste : une "
            "livraison, une annulation du non-livré et un retour se remplacent par le geste "
            "des commandes (M-19, `commandes/remplacement.py`)."
        )
    if original.nature not in NATURES_REMPLACABLES:
        raise RefusMetier(
            f"« {Nature(original.nature).label} » ne se remplace pas par ce geste : "
            "seules l'entrée, la correction et le stock initial le permettent (M-18)."
        )


def exiger_non_remplace(original: Operation) -> None:
    """Un original ne se remplace qu'une fois ; l'index unique de `remplace` le garde aussi."""
    remplacant = Operation.objects.filter(remplace=original).first()
    if remplacant is not None:
        raise RefusMetier(
            f"{numero_operation(original.nature, original.pk)} est déjà remplacée par "
            f"{numero_operation(remplacant.nature, remplacant.pk)} : "
            "on remplace le document corrigé, pas l'original (ADR 0020).",
            remplace_par=remplacant.pk,
        )


def _corrige_lu(
    original: Operation,
    lignes: Iterable[tuple[object, object]],
    site_id: object,
    reference: str | None,
    nom_fichier: str | None,
    empreinte: str | None,
) -> tuple[_Corrige, list[int]]:
    """Lit le corrigé comme le geste de sa nature ; rend aussi le rang reçu de chaque ligne."""
    if original.nature == Nature.ENTREE:
        lues = lire_lignes(lignes, lire_quantite, "Une entrée porte au moins un article.", site_id)
        reference = original.reference if reference is None else reference
        if not isinstance(reference, str):
            raise RefusMetier("La référence d'une entrée est un texte.")
        reference = reference.strip()
        if len(reference) > LONGUEUR_REFERENCE:
            raise RefusMetier(
                f"La référence d'une entrée a {LONGUEUR_REFERENCE} caractères au plus."
            )
        return _Corrige(lues, reference), list(range(1, len(lues) + 1))
    if original.nature == Nature.CORRECTION:
        lues = lire_lignes(
            lignes, lire_quantite_signee, "Une correction porte au moins un article.", site_id
        )
        return _Corrige(lues, ""), list(range(1, len(lues) + 1))
    aucune = "Un stock initial porte au moins un article de quantité non nulle (H53)."
    if nom_fichier is None or empreinte is None:
        raise RefusMetier("Un stock initial remplacé porte le nom et l'empreinte de son fichier.")
    reference = reference_du_fichier(nom_fichier, empreinte)
    rangs, lues = [], []
    for rang, ligne in enumerate(lire_lignes(lignes, lire_quantite_ou_zero, aucune, site_id), 1):
        if ligne.quantite != 0:
            rangs.append(rang)
            lues.append(ligne)
    if not lues:
        raise RefusMetier(aucune)
    return _Corrige(lues, reference), rangs


def lignes_inverses(original: Operation, *, avec_transit: bool = False) -> list[Ligne]:
    """Les mouvements de l'original, signes inversés. Entrée, correction et stock initial
    n'écrivent pas de transit : un document qui en écrit ne se remplace que par le geste des
    transferts (`avec_transit`, M-20)."""
    mouvements = list(Mouvement.objects.filter(operation=original).order_by("id"))
    if not avec_transit and any(mouvement.en_transit for mouvement in mouvements):
        raise RefusMetier("Un document qui écrit du transit ne se remplace pas par ce geste.")
    return [
        Ligne(article=m.article_id, quantite=-m.quantite, site=m.site_id, en_transit=m.en_transit)
        for m in mouvements
    ]


def _ecrire_corrige(
    utilisateur, original, cle, corrige, rangs, site_id, date_reelle, motif, maintenant
) -> Enregistrement:
    try:
        return enregistrer_operation(
            utilisateur,
            nature=original.nature,
            site=site_id,
            date_reelle=date_reelle,
            cle=cle,
            lignes=corrige.lignes,
            motif=motif,
            reference=corrige.reference,
            maintenant=maintenant,
            remplace=original.pk,
            date_libre=True,
        )
    except RefusMetier as refus:  # les rangs du service : ceux des lignes gardées
        for ligne in refus.details.get("lignes", []):
            ligne["rang"] = rangs[ligne["rang"] - 1]
        raise


def ecrire_contre(utilisateur, original, cle_contre, contre, motif, maintenant) -> Enregistrement:
    """La contre-passation de `original` sous la clé `cle_contre`, avec le constat du service
    (A-30) ; un refus se dit en mots."""
    try:
        return enregistrer_operation(
            utilisateur,
            nature=Nature.CONTRE_PASSATION,
            site=original.site_id,
            date_reelle=original.date_reelle,
            cle=cle_contre,
            lignes=contre,
            motif=motif,
            maintenant=maintenant,
            annule=original.pk,
            date_libre=True,
        )
    except RefusMetier as refus:
        lignes = refus.details.get("lignes")
        if not lignes:
            raise
        # Les rangs seraient ceux de l'original, pas ceux des lignes reçues : on les dit en mots.
        numero = numero_operation(original.nature, original.pk)
        raison = " ; ".join(ligne["message"] for ligne in lignes)
        # Plus un manque de stock (ADR 0027) : un article ou un site archivé, une borne du solde.
        raise RefusMetier(f"Annuler {numero} est refusé : {raison}") from None


def _rejeu(original: Operation, corrige: Operation) -> Remplacement:
    """La clé est déjà celle d'un remplacement de cet original : rien n'est écrit."""
    if corrige.remplace_id != original.pk:
        raise CleDejaUtilisee()
    contre = Operation.objects.get(annule=original)
    return Remplacement(original, contre, corrige, deja_enregistre=True)


def _verrouiller_site(site_id: int) -> None:
    """Verrou exclusif du site d'un stock initial remplacé, comme son import (T92)."""
    with connection.cursor() as curseur:
        curseur.execute(f"SELECT id FROM {Site._meta.db_table} WHERE id = %s FOR UPDATE", [site_id])


def _exiger_date_avant_les_gestes_du_site(site_id: int, date_reelle: datetime) -> None:
    """Aucun geste avant le stock initial de son site (B7) : le corrigé n'est pas daté après le
    premier geste du site, hors stock initial et contre-passations de stock initial."""
    premier = (
        Operation.objects.filter(site_id=site_id)
        .exclude(nature=Nature.STOCK_INITIAL)
        .exclude(nature=Nature.CONTRE_PASSATION, annule__nature=Nature.STOCK_INITIAL)
        .order_by("date_reelle", "id")
        .first()
    )
    if premier is not None:
        jour = jour_a_bamako(premier.date_reelle).isoformat()
        controler_ordre(
            premier.date_reelle,
            date_reelle,
            geste=f"{numero_operation(premier.nature, premier.pk)}, premier geste du site ({jour})",
            parent="stock initial remplacé",
        )
