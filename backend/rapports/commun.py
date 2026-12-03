"""Aides communes à tous les rapports (A-5 ; réutilisées par A-6 et A-7, T205, T209).

Un rapport nouveau écrit sa requête (un `QuerySet` de dictionnaires typés) et ses
`Colonne` (`rapports/export.py`), puis deux routes qui l'appellent avec les mêmes
filtres : `GET /rapports/<nom>` (page JSON, `en_json`) et `GET /rapports/<nom>.xlsx`
(`telecharger`, `openapi_extra=FICHIER_XLSX`, `nom_de_fichier`). Ici :
- `sites_lus` : le périmètre en lecture, et le site demandé (403 s'il n'est pas lisible) ;
- `Periode`, `periode`, `debut`, `fin` : jours `AAAA-MM-JJ` stricts, compris, à Bamako ;
  sans borne, les `JOURS_PAR_DEFAUT` derniers jours (T208) ;
- `Id` : un identifiant en filtre, borné à la colonne `bigint` (422 hors des bornes, jamais 500) ;
- `numero_d_operation`, `numero_de_commande` : le numéro affiché
  (ADR 0018) en SQL, construit depuis `metier/numeros.py`, seul endroit de la règle ; JSON et
  Excel lisent la même colonne.
- `sites_du_magasin` : le magasin et ses entrepôts lisibles (A-27) ;
- `vivants` : des mouvements sans les documents remplacés ni leurs contre-passations (A-21).
"""

import re
from datetime import date, datetime, timedelta
from typing import Annotated

from django.db.models import Case, CharField, F, Q, QuerySet, Value, When
from django.db.models.functions import Cast, Concat
from django.utils import timezone
from ninja import Field, Schema
from pydantic import BeforeValidator

from comptes.perimetre import SiteNonAutorise, sites_en_lecture
from config.erreurs import Erreur
from metier.dates import debut_du_jour_a_bamako, jour_a_bamako
from metier.erreurs import RefusMetier
from metier.numeros import PREFIXE_COMMANDE, PREFIXES, SEPARATEUR
from referentiels.models import Site
from stock.models import Nature

from .export import TYPE_XLSX

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
JOURS_PAR_DEFAUT = 90  # comme la fiche article (porteur, 2026-11-23 ; T189, T208)
ID_MAX = 2**63 - 1  # bigint de PostgreSQL
MESSAGE_PERIODE_INVERSEE = "La période est inversée : « depuis » doit précéder « jusqua »."
JOUR_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
FICHIER_XLSX = {
    "responses": {
        "200": {
            "description": "Fichier Excel du rapport",
            "content": {TYPE_XLSX: {"schema": {"type": "string", "format": "binary"}}},
        }
    }
}


def jour_iso(valeur):
    """Refuse « 0 », un horodatage ou une date avec heure : `AAAA-MM-JJ` seulement (T207)."""
    if isinstance(valeur, str) and JOUR_ISO.fullmatch(valeur):
        return valeur
    raise ValueError("date attendue en AAAA-MM-JJ")


Jour = Annotated[date, BeforeValidator(jour_iso)]
Id = Annotated[int, Field(ge=-ID_MAX - 1, le=ID_MAX)]


def _prefixe_et_cle(prefixe: str, cle: str):
    return Concat(Value(prefixe + SEPARATEUR), Cast(F(cle), CharField()), output_field=CharField())


def numero_d_operation(nature: str, cle: str) -> Case:
    """« LIV-1234 » depuis les champs `nature` et `cle` d'une opération ; nul sans opération
    (une réception absente) plutôt que « REC- »."""
    return Case(
        *[
            When(Q(**{nature: valeur, f"{cle}__isnull": False}), then=_prefixe_et_cle(p, cle))
            for valeur, p in PREFIXES.items()
        ],
        default=Value(None),
        output_field=CharField(),
    )


def numero_de_commande(cle: str):
    """« CMD-42 » depuis le champ `cle` d'une commande."""
    return _prefixe_et_cle(PREFIXE_COMMANDE, cle)


class Periode(Schema):
    depuis: Jour | None = None
    jusqua: Jour | None = None


def aujourdhui() -> date:
    return jour_a_bamako(timezone.now())


def periode(filtres: Periode) -> tuple[date | None, date | None]:
    """La période demandée, ou les `JOURS_PAR_DEFAUT` derniers jours si aucune borne ;
    une période inversée lève `RefusMetier` (422)."""
    if filtres.depuis is None and filtres.jusqua is None:
        return aujourdhui() - timedelta(days=JOURS_PAR_DEFAUT), None
    if filtres.depuis and filtres.jusqua and filtres.depuis > filtres.jusqua:
        raise RefusMetier(MESSAGE_PERIODE_INVERSEE)
    return filtres.depuis, filtres.jusqua


def nom_de_fichier(nom: str, depuis: date | None, jusqua: date | None) -> str:
    """« mouvements_2026-08-28_au_2026-11-26 » : la période du fichier se lit dans son nom,
    jours compris (porteur, 2026-11-26) ; sans borne basse, « debut » ; sans borne haute,
    le jour de l'export à Bamako."""
    return f"{nom}_{depuis or 'debut'}_au_{jusqua or aujourdhui()}"


def debut(jour: date) -> datetime:
    """Premier instant du jour `jour` à Bamako."""
    return debut_du_jour_a_bamako(jour)


def fin(jour: date) -> datetime:
    """Premier instant qui n'appartient plus au jour `jour` (T23)."""
    try:
        return debut_du_jour_a_bamako(jour) + timedelta(days=1)
    except OverflowError:
        raise RefusMetier("Ce jour est hors du calendrier.") from None


def sites_lus(utilisateur, site) -> list[int]:
    """Sites lus par la requête : `site` s'il est lisible, sinon tous ceux de la lecture
    (archivés compris, B4). Un site non lisible, inconnu ou mal formé lève
    `SiteNonAutorise` (403, même texte, T49)."""
    lisibles = sites_en_lecture(utilisateur)
    if site is None:
        return list(lisibles.values_list("pk", flat=True))
    if isinstance(site, bool) or not isinstance(site, int) or not -ID_MAX <= site <= ID_MAX:
        raise SiteNonAutorise()
    if not lisibles.filter(pk=site).exists():
        raise SiteNonAutorise()
    return [site]


MESSAGE_PAS_UN_MAGASIN = "Ce site n'est pas un magasin."


def sites_du_magasin(utilisateur, magasin) -> list[int]:
    """Le magasin et ses entrepôts que l'utilisateur lit (filtre « magasin et ses entrepôts »,
    A-27, T895). Le magasin doit être lisible (sinon `SiteNonAutorise`, 403, même texte, T49) ;
    un site lisible qui n'est pas un magasin lève `RefusMetier` (422)."""
    (magasin_id,) = sites_lus(utilisateur, magasin)
    lisibles = sites_en_lecture(utilisateur)
    if not lisibles.filter(pk=magasin_id, nature=Site.Nature.MAGASIN).exists():
        raise RefusMetier(MESSAGE_PAS_UN_MAGASIN, champs={"magasin": MESSAGE_PAS_UN_MAGASIN})
    entrepots = Q(magasin_id=magasin_id, nature=Site.Nature.DEPOT)
    return list(lisibles.filter(Q(pk=magasin_id) | entrepots).values_list("pk", flat=True))


def vivants(mouvements: QuerySet) -> QuerySet:
    """Les mouvements des seuls documents vivants (ADR 0020, A-21) : sans ceux d'un original
    remplacé ni ceux de sa contre-passation, qui s'annulent à la même date réelle ; le corrigé
    compte à leur place. Pour les cumuls (bilan, corrections) ; le journal montre tout."""
    return mouvements.filter(operation__remplacee_par__isnull=True).exclude(
        operation__nature=Nature.CONTRE_PASSATION
    )
