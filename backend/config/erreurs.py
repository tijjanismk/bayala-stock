"""Traduction des erreurs en réponses de l'API, en français (T177, consigne « API »).

Corps de toute erreur : `{"detail": "...", "champs": {...}, "lignes": [...], "droit": "..."}`,
les trois derniers facultatifs. Statuts :
- 422 : erreur de saisie (validation de ninja, `ValidationError` de Django, `RefusMetier`) ;
- 403 : `RefusMetier` porteur de `details["droit"]` (sans le droit), `SiteNonAutorise`, CSRF ;
- 404 : objet inconnu ; un objet d'un autre site répond de même (T183) ;
- 409 : `CleDejaUtilisee` (ADR 0007), `CommandeFigee` (T192).

`installer(api)` branche ces traductions sur une API ninja ; une route n'a qu'à
lever l'exception, jamais à construire la réponse d'erreur elle-même.
"""

from typing import Any

from django.core.exceptions import NON_FIELD_ERRORS
from django.core.exceptions import ValidationError as ErreurDjango
from django.http import Http404
from ninja import Schema
from ninja.errors import ValidationError as ErreurDeValidation
from pydantic import model_serializer

from commandes.services import CommandeFigee
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from stock.services import CleDejaUtilisee

MESSAGE_INTROUVABLE = "Introuvable."
MESSAGE_SAISIE_REFUSEE = "La saisie est refusée."

# Détails d'un `RefusMetier` que l'écran reçoit ; les autres restent au serveur.
DETAILS_PUBLICS = ("lignes", "droit", "annulation_possible", "champs")
# Erreurs qui visent le corps entier, pas un champ.
ERREURS_DU_CORPS = ("json_invalid", "model_attributes_type", "dict_type")


class Erreur(Schema):
    """Corps d'une erreur ; les champs facultatifs absents ne sont pas écrits."""

    detail: str
    champs: dict[str, str] | None = None
    lignes: list[dict[str, Any]] | None = None
    droit: str | None = None
    annulation_possible: bool | None = None  # refus de livraison, à qui peut annuler (T104)

    @model_serializer(mode="wrap")
    def sans_les_absents(self, suite):
        return {cle: valeur for cle, valeur in suite(self).items() if valeur is not None}


def message_de_validation(erreur: dict) -> str:
    """Message en français d'une erreur de pydantic (validation de ninja)."""
    contexte = erreur.get("ctx") or {}
    permises = str(contexte.get("expected")).replace(" or ", " ou ")  # « 'a' or 'b' » de pydantic
    messages = {
        "missing": "Ce champ est obligatoire.",
        "string_type": "Ce champ est un texte.",
        "string_too_short": "Ce champ ne peut pas être vide.",
        "string_too_long": f"Ce champ a {contexte.get('max_length')} caractères au plus.",
        "int_type": "Ce champ est un nombre entier.",
        "int_parsing": "Ce champ est un nombre entier.",
        "bool_type": "Ce champ vaut vrai ou faux.",
        "bool_parsing": "Ce champ vaut vrai ou faux.",
        "greater_than_equal": f"Ce champ vaut au moins {contexte.get('ge')}.",
        "less_than_equal": f"Ce champ vaut au plus {contexte.get('le')}.",
        "literal_error": f"Valeurs permises : {permises}.",
        "json_invalid": "Le corps de la requête n'est pas un JSON valide.",
        "model_attributes_type": "Le corps de la requête est un objet JSON.",
        "dict_type": "Le corps de la requête est un objet JSON.",
        "extra_forbidden": "Ce champ n'est pas permis.",
        "date_iso": "Une date est un texte ISO 8601 avec son fuseau.",  # A-4, T201
    }
    return messages.get(erreur.get("type"), "Valeur refusée.")


def nom_du_champ(erreur: dict) -> str | None:
    """Le champ en défaut : dernier nom de l'emplacement, hors « body », « query »…"""
    noms = [str(partie) for partie in erreur.get("loc", ()) if isinstance(partie, str)]
    noms = [nom for nom in noms if nom not in ("body", "query", "path", "header", "cookie")]
    return noms[-1] if noms else None


def corps_de_validation(erreurs: list[dict]) -> dict:
    champs: dict[str, str] = {}
    sans_champ: list[str] = []
    for erreur in erreurs:
        nom = nom_du_champ(erreur)
        message = message_de_validation(erreur)
        if nom is None or erreur.get("type") in ERREURS_DU_CORPS:
            sans_champ.append(message)
        else:
            champs.setdefault(nom, message)
    if sans_champ:
        detail = sans_champ[0]
    else:
        nom, message = next(iter(champs.items()))
        detail = f"« {nom} » : {message}"
    corps: dict = {"detail": detail}
    if champs:
        corps["champs"] = champs
    return corps


def corps_django(erreur: ErreurDjango) -> dict:
    """`ValidationError` de Django (`full_clean()`) : champs nommés, sinon message général."""
    if not hasattr(erreur, "error_dict"):
        return {"detail": erreur.messages[0] if erreur.messages else MESSAGE_SAISIE_REFUSEE}
    champs = {
        nom: messages[0]
        for nom, messages in erreur.message_dict.items()
        if nom != NON_FIELD_ERRORS and messages
    }
    generaux = erreur.message_dict.get(NON_FIELD_ERRORS) or []
    if generaux:
        detail = generaux[0]
    elif champs:
        nom, message = next(iter(champs.items()))
        detail = f"« {nom} » : {message}"
    else:
        detail = MESSAGE_SAISIE_REFUSEE
    corps: dict = {"detail": detail}
    if champs:
        corps["champs"] = champs
    return corps


def installer(api) -> None:
    """Branche les traductions sur `api` (l'API du projet, ou une API d'essai)."""

    @api.exception_handler(RefusMetier)
    def refus_metier(request, exc: RefusMetier):
        corps = {"detail": exc.message}
        corps.update({cle: exc.details[cle] for cle in DETAILS_PUBLICS if cle in exc.details})
        statut = 403 if "droit" in exc.details else 422
        return api.create_response(request, corps, status=statut)

    @api.exception_handler(SiteNonAutorise)
    def site_non_autorise(request, exc: SiteNonAutorise):
        """Site hors du périmètre (ADR 0002) : 403, message en français."""
        return api.create_response(request, {"detail": exc.message}, status=403)

    @api.exception_handler(CleDejaUtilisee)
    def cle_deja_utilisee(request, exc: CleDejaUtilisee):
        return api.create_response(request, {"detail": exc.message}, status=409)

    @api.exception_handler(CommandeFigee)
    def commande_figee(request, exc: CommandeFigee):
        """Modification d'une commande figée (H6, ADR 0008) : 409 (T192)."""
        return api.create_response(request, {"detail": exc.message}, status=409)

    @api.exception_handler(ErreurDeValidation)
    def validation(request, exc: ErreurDeValidation):
        return api.create_response(request, corps_de_validation(exc.errors), status=422)

    @api.exception_handler(ErreurDjango)
    def validation_django(request, exc: ErreurDjango):
        return api.create_response(request, corps_django(exc), status=422)

    @api.exception_handler(Http404)
    def introuvable(request, exc: Http404):
        message = str(exc) if exc.args else MESSAGE_INTROUVABLE
        return api.create_response(request, {"detail": message}, status=404)
