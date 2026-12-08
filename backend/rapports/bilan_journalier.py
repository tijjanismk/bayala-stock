"""Feuille de stock d'une journée, avec les références des mouvements sur demande."""

from collections import defaultdict
from dataclasses import replace
from itertools import count
from typing import Literal

from django.db.models import BigIntegerField, Case, F, Sum, Value, When

from comptes.perimetre import sites_en_lecture
from documents.ecriture import quantite_lisible
from metier.numeros import numero_commande, numero_operation
from stock.models import Nature

from .bilan import lignes_du_stock, mouvements_du_bilan
from .commun import debut, fin
from .export import Colonne

DetailBilan = Literal["aucun", "commande", "livraison", "retour"]
COLONNES_JOURNALIER = [
    Colonne("rang", "N°", "entier", 7),
    Colonne("article_nom", "Désignation", "texte", 29),
    Colonne("stock_debut", "SI", "quantite", 12),
    Colonne("entree", "Entrée", "quantite", 17),
    Colonne("sortie", "Sortie", "quantite", 17),
    Colonne("stock_fin", "SF", "quantite", 12),
]
FLUX = ("entree", "sortie")
QUANTITES = ("stock_debut", *FLUX, "stock_fin")


def colonnes_journalieres(detail: DetailBilan) -> list[Colonne]:
    return [
        replace(colonne, genre="texte_multiligne")
        if detail != "aucun" and colonne.cle in FLUX
        else colonne
        for colonne in COLONNES_JOURNALIER
    ]


def bilan_journalier(utilisateur, site, jour, article):
    mouvements = mouvements_du_bilan(utilisateur, site, article)
    lignes = lignes_du_stock(mouvements, jour, jour, journalier=True)
    return lignes.order_by("article_nom", "article_code", "article_id"), mouvements.filter(
        date_reelle__gte=debut(jour), date_reelle__lt=fin(jour)
    )


def documents_lisibles(mouvements, utilisateur, detail: DetailBilan):
    sites = sites_en_lecture(utilisateur).values("pk")
    if detail == "commande":
        return mouvements.annotate(
            document=Case(
                When(
                    operation__livraison__commande__magasin_id__in=sites,
                    then=F("operation__livraison__commande_id"),
                ),
                When(
                    operation__retour__livraison__commande__magasin_id__in=sites,
                    then=F("operation__retour__livraison__commande_id"),
                ),
                output_field=BigIntegerField(),
            )
        )
    if detail == "livraison":
        return mouvements.annotate(
            document=Case(
                When(operation__nature=Nature.LIVRAISON, then=F("operation_id")),
                When(
                    operation__retour__livraison__operation__site_id__in=sites,
                    then=F("operation__retour__livraison_id"),
                ),
                output_field=BigIntegerField(),
            )
        )
    return mouvements.filter(operation__nature=Nature.RETOUR).annotate(document=F("operation_id"))


def completer_journalier(utilisateur, mouvements, detail: DetailBilan, *, depart=1, export=False):
    """Numérote le même ordre partout et complète seulement les articles du paquet lu."""
    rangs = count(depart)

    def completer(lignes):
        pieces = defaultdict(list)
        if detail != "aucun" and lignes:
            par_piece = (
                documents_lisibles(
                    mouvements.filter(article_id__in=[ligne["article_id"] for ligne in lignes]),
                    utilisateur,
                    detail,
                )
                .exclude(document=None)
                .annotate(
                    flux=Case(When(quantite__gt=0, then=Value("entree")), default=Value("sortie"))
                )
                .values("article_id", "flux", "document")
                .annotate(somme=Sum("quantite"))
                .order_by("article_id", "document")
            )
            for ligne in par_piece:
                document = ligne["document"]
                numero = (
                    numero_commande(document)
                    if detail == "commande"
                    else numero_operation(detail, document)
                )
                pieces[ligne["article_id"], ligne["flux"]].append(
                    {"numero": numero, "quantite": str(abs(ligne["somme"]))}
                )

        for ligne in lignes:
            ligne["rang"] = next(rangs)
            for flux in FLUX:
                details = pieces.get((ligne["article_id"], flux), [])
                if export and detail != "aucun":
                    ligne[flux] = "\n".join(
                        [
                            quantite_lisible(str(ligne[flux])),
                            *[
                                f"{quantite_lisible(piece['quantite'])} {piece['numero']}"
                                for piece in details
                            ],
                        ]
                    )
                if not export:
                    ligne[f"details_{flux}"] = details
        return lignes

    return completer
