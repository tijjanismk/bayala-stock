"""L'avertissement de stock négatif des réponses d'écriture (ADR 0027, B2 ; A-30).

Le service rend, par appel, le stock écrit après chaque ligne hors transit
(`Enregistrement.stocks`, T1042). Un geste qui appelle le service plusieurs fois remonte
tous ses constats, dans l'ordre des appels ; la route garde le dernier de chaque (site,
article), le seul qui dise le stock laissé par le geste, puis ne retient que les négatifs
(T1060). Au rejeu d'une clé le constat est vide : pas d'avertissement (T1043, T1063).

Une ligne de réponse porte alors `stock_negatif`, le stock écrit après le geste en chaîne
décimale ; le champ est absent quand ce stock n'est pas négatif : c'est un avertissement,
jamais un refus, et rien d'avant ne change de forme.

Annuler et remplacer (ADR 0020) écrit plusieurs documents : le stock laissé se dit sur les
lignes du corrigé, et sur celles de la contre-passation pour un (site, article) que plus
aucun corrigé ne porte (T1062) ; l'original n'en dit rien.
"""

from collections.abc import Iterable
from decimal import Decimal
from typing import ClassVar

from ninja import Schema
from pydantic import model_serializer

from .models import Mouvement, Operation
from .services import StockApres

Negatifs = dict[tuple[int, int], Decimal]  # (site, article) → stock écrit, négatif


def stocks_negatifs(stocks: Iterable[StockApres]) -> Negatifs:
    """Le dernier constat de chaque (site, article), s'il est négatif."""
    derniers: dict[tuple[int, int], Decimal] = {}
    for stock in stocks:
        derniers[(stock.site, stock.article)] = stock.quantite
    return {cle: valeur for cle, valeur in derniers.items() if valeur < 0}


def stock_negatif(negatifs: Negatifs, site_id: int, article_id: int) -> str | None:
    """Le stock négatif écrit sur ce site pour cet article, en chaîne décimale, ou `None`."""
    valeur = negatifs.get((site_id, article_id))
    return None if valeur is None else str(valeur)


def hors_des_corriges(negatifs: Negatifs, corriges: Iterable[Operation]) -> Negatifs:
    """Les stocks négatifs d'un remplacement que ne disent pas déjà les lignes de ses
    corrigés : ceux que la contre-passation dira (T1062)."""
    if not negatifs:
        return {}
    dits = set(
        Mouvement.objects.filter(operation__in=list(corriges), en_transit=False).values_list(
            "site_id", "article_id"
        )
    )
    return {cle: valeur for cle, valeur in negatifs.items() if cle not in dits}


class AvecAvertissements(Schema):
    """Une ligne de réponse qui peut porter des avertissements de stock négatif : les champs
    nommés dans `AVERTISSEMENTS` ne sont écrits que s'ils ont une valeur."""

    AVERTISSEMENTS: ClassVar[tuple[str, ...]] = ()

    @model_serializer(mode="wrap")
    def sans_avertissement_vide(self, suite):
        rendu = suite(self)
        for nom in self.AVERTISSEMENTS:
            if rendu.get(nom) is None:
                rendu.pop(nom, None)
        return rendu


class LigneAvertie(AvecAvertissements):
    """Une ligne d'un seul site : `stock_negatif`, le stock écrit après le geste."""

    AVERTISSEMENTS: ClassVar[tuple[str, ...]] = ("stock_negatif",)

    stock_negatif: str | None = None
