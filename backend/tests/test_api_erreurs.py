"""A-1 : traduction des erreurs en réponses de l'API (T177, consigne « API »).

Aucune route de A-1 ne lève `RefusMetier` à lignes ni `CleDejaUtilisee` : la traduction
se prouve sur l'API du projet par `api.on_exception`, comme dans `test_perimetre.py`.
"""

import json
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.http import Http404
from django.test import RequestFactory
from ninja.errors import ValidationError as ErreurDeValidation

from config.api import api
from metier.erreurs import RefusMetier
from stock.services import CleDejaUtilisee


def reponse_a(exc):
    reponse = api.on_exception(RequestFactory().post("/api/"), exc)
    return reponse.status_code, json.loads(reponse.content)


def test_un_refus_metier_rend_422_avec_ses_lignes_et_rien_d_autre():
    ligne = {"rang": 1, "site_id": 3, "en_transit": False, "manque": Decimal("2.500")}

    statut, corps = reponse_a(RefusMetier("1 ligne refusée.", lignes=[ligne], nom="interne"))

    assert statut == 422
    assert corps == {
        "detail": "1 ligne refusée.",
        "lignes": [{"rang": 1, "site_id": 3, "en_transit": False, "manque": "2.500"}],
    }


def test_un_refus_sans_le_droit_rend_403_avec_le_droit():
    refus = RefusMetier("Vous n'avez pas le droit de livrer.", droit="commandes.livrer")

    assert reponse_a(refus) == (
        403,
        {"detail": "Vous n'avez pas le droit de livrer.", "droit": "commandes.livrer"},
    )


def test_une_cle_deja_utilisee_rend_409():
    assert reponse_a(CleDejaUtilisee()) == (
        409,
        {"detail": "Cette clé désigne déjà un autre geste : rien n'a été enregistré."},
    )


def test_une_validation_django_nomme_ses_champs_ou_donne_son_message_general():
    assert reponse_a(ValidationError({"nom": "Trop long."})) == (
        422,
        {"detail": "« nom » : Trop long.", "champs": {"nom": "Trop long."}},
    )
    assert reponse_a(ValidationError("Ce client a une commande non soldée.")) == (
        422,
        {"detail": "Ce client a une commande non soldée."},
    )


def test_une_validation_de_ninja_est_traduite_avec_le_champ():
    erreurs = [
        {"type": "missing", "loc": ("body", "saisie", "nom"), "msg": "Field required"},
        {"type": "string_too_long", "loc": ("body", "saisie", "code"), "ctx": {"max_length": 30}},
    ]

    assert reponse_a(ErreurDeValidation(erreurs)) == (
        422,
        {
            "detail": "« nom » : Ce champ est obligatoire.",
            "champs": {
                "nom": "Ce champ est obligatoire.",
                "code": "Ce champ a 30 caractères au plus.",
            },
        },
    )


def test_un_corps_qui_n_est_pas_du_json_est_refuse_sans_champ():
    erreurs = [{"type": "json_invalid", "loc": ("body", "saisie"), "msg": "Invalid JSON"}]

    assert reponse_a(ErreurDeValidation(erreurs)) == (
        422,
        {"detail": "Le corps de la requête n'est pas un JSON valide."},
    )


def test_un_objet_inconnu_rend_404_avec_son_message():
    assert reponse_a(Http404("Commande inconnue.")) == (404, {"detail": "Commande inconnue."})
    assert reponse_a(Http404()) == (404, {"detail": "Introuvable."})
