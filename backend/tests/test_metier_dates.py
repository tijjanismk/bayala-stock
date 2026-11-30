"""Dates réelles : pas de futur, antidatage à deux droits (H35, T34, T41), ordre (H45, B7)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from metier.dates import (
    FUSEAU,
    controler_date_reelle,
    controler_date_saisie,
    controler_ordre,
    jour_a_bamako,
)
from metier.erreurs import RefusMetier

MAINTENANT = datetime(2026, 11, 23, 10, 0, tzinfo=FUSEAU)
SANS_DROIT = {"antidater": False, "antidater_long": False}
ANTIDATER = {"antidater": True, "antidater_long": False}
ANTIDATER_LONG = {"antidater": False, "antidater_long": True}


def il_y_a(jours: int, heure: int = 9) -> datetime:
    """Le jour J - jours à Bamako, à l'heure donnée."""
    return (MAINTENANT - timedelta(days=jours)).replace(hour=heure)


def test_plus_tot_le_meme_jour_est_libre():
    controler_date_reelle(MAINTENANT.replace(hour=0, minute=0), MAINTENANT, **SANS_DROIT)
    controler_date_reelle(MAINTENANT, MAINTENANT, **SANS_DROIT)


def test_le_futur_est_refuse_meme_avec_tous_les_droits():
    with pytest.raises(RefusMetier, match="futur"):
        controler_date_reelle(
            MAINTENANT + timedelta(seconds=1),
            MAINTENANT,
            antidater=True,
            antidater_long=True,
        )


def test_la_veille_est_refusee_sans_le_droit():
    with pytest.raises(RefusMetier, match="« antidater »"):
        controler_date_reelle(il_y_a(1, heure=23), MAINTENANT, **SANS_DROIT)


def test_les_jours_se_comptent_au_calendrier_pas_par_24_heures():
    """Hier à 23 h, c'est moins de 24 heures, mais c'est la veille."""
    with pytest.raises(RefusMetier):
        controler_date_reelle(
            datetime(2026, 11, 22, 23, 59, tzinfo=FUSEAU),
            datetime(2026, 11, 23, 0, 1, tzinfo=FUSEAU),
            **SANS_DROIT,
        )


@pytest.mark.parametrize("jours", [1, 2])
def test_avec_antidater_la_veille_et_l_avant_veille_passent(jours):
    controler_date_reelle(il_y_a(jours, heure=0), MAINTENANT, **ANTIDATER)


@pytest.mark.parametrize("jours", [3, 7, 8])
def test_avec_antidater_trois_jours_et_plus_sont_refuses(jours):
    with pytest.raises(RefusMetier):
        controler_date_reelle(il_y_a(jours), MAINTENANT, **ANTIDATER)


@pytest.mark.parametrize("jours", [1, 2, 3, 7])
def test_avec_antidater_long_sept_jours_passent(jours):
    controler_date_reelle(il_y_a(jours, heure=0), MAINTENANT, **ANTIDATER_LONG)


@pytest.mark.parametrize("droits", [ANTIDATER_LONG, {"antidater": True, "antidater_long": True}])
def test_avec_antidater_long_huit_jours_sont_refuses(droits):
    with pytest.raises(RefusMetier, match="plus de 7 jours"):
        controler_date_reelle(il_y_a(8, heure=23), MAINTENANT, **droits)


def test_trois_jours_demandent_antidater_long():
    with pytest.raises(RefusMetier, match="« antidater long »") as refus:
        controler_date_reelle(il_y_a(3), MAINTENANT, **ANTIDATER)
    assert refus.value.details == {"jours": 3}


def test_une_date_en_utc_compte_au_jour_de_bamako():
    controler_date_reelle(
        datetime(2026, 11, 23, 0, 30, tzinfo=UTC), MAINTENANT.astimezone(UTC), **SANS_DROIT
    )
    assert jour_a_bamako(datetime(2026, 11, 23, 0, 30, tzinfo=UTC)).isoformat() == "2026-11-23"


def test_une_date_d_un_autre_fuseau_compte_au_jour_de_bamako():
    """00 h 30 à UTC+2 le 23, c'est 22 h 30 le 22 à Bamako : la veille, refusée sans le droit."""
    plus_deux = timezone(timedelta(hours=2))
    date_reelle = datetime(2026, 11, 23, 0, 30, tzinfo=plus_deux)
    assert jour_a_bamako(date_reelle).isoformat() == "2026-11-22"
    with pytest.raises(RefusMetier, match="« antidater »"):
        controler_date_reelle(date_reelle, MAINTENANT, **SANS_DROIT)


@pytest.mark.parametrize(
    ("date_reelle", "maintenant"),
    [(datetime(2026, 11, 23, 9), MAINTENANT), (MAINTENANT, datetime(2026, 11, 23, 10))],
)
def test_une_date_sans_fuseau_est_refusee(date_reelle, maintenant):
    with pytest.raises(RefusMetier, match="fuseau"):
        controler_date_reelle(date_reelle, maintenant, **SANS_DROIT)


def test_un_geste_date_avant_son_parent_est_refuse():
    commande = datetime(2026, 11, 20, 10, 0, tzinfo=FUSEAU)
    with pytest.raises(RefusMetier, match="« livraison ».*« commande »") as refus:
        controler_ordre(
            commande - timedelta(minutes=1), commande, geste="livraison", parent="commande"
        )
    assert refus.value.details == {"geste": "livraison", "parent": "commande"}


def test_un_geste_a_la_meme_date_ou_apres_son_parent_passe():
    envoi = datetime(2026, 11, 20, 10, 0, tzinfo=FUSEAU)
    controler_ordre(envoi, envoi, geste="réception", parent="envoi")
    controler_ordre(envoi + timedelta(days=1), envoi, geste="réception", parent="envoi")


def test_aucun_geste_avant_le_stock_initial_du_site():
    stock_initial = datetime(2026, 11, 1, 8, 0, tzinfo=FUSEAU)
    with pytest.raises(RefusMetier, match="stock initial"):
        controler_ordre(
            datetime(2026, 10, 31, 17, 0, tzinfo=FUSEAU),
            stock_initial,
            geste="entrée",
            parent="stock initial",
        )


def test_l_ordre_compare_les_instants_quel_que_soit_le_fuseau():
    parent = datetime(2026, 11, 20, 10, 0, tzinfo=FUSEAU)
    controler_ordre(parent.astimezone(UTC), parent, geste="retour", parent="livraison")


def test_borne_d_antidater_j_moins_2_a_23_h_59_acceptee():
    controler_date_reelle(datetime(2026, 11, 21, 23, 59, tzinfo=FUSEAU), MAINTENANT, **ANTIDATER)


def test_borne_d_antidater_j_moins_3_a_00_h_00_refusee():
    with pytest.raises(RefusMetier, match="« antidater long »"):
        controler_date_reelle(datetime(2026, 11, 20, 0, 0, tzinfo=FUSEAU), MAINTENANT, **ANTIDATER)


# Début d'un jour à Bamako (M-11, T23)


def test_le_debut_du_jour_est_minuit_a_bamako():
    from datetime import date

    from metier.dates import debut_du_jour_a_bamako

    debut = debut_du_jour_a_bamako(date(2026, 11, 3))
    assert debut == datetime(2026, 11, 3, 0, 0, tzinfo=FUSEAU)
    assert jour_a_bamako(debut) == date(2026, 11, 3)
    assert jour_a_bamako(debut - timedelta(seconds=1)) == date(2026, 11, 2)


def test_le_debut_du_jour_refuse_une_date_avec_heure():
    from metier.dates import debut_du_jour_a_bamako

    with pytest.raises(RefusMetier, match="sans heure"):
        debut_du_jour_a_bamako(MAINTENANT)


# Date de saisie d'un superutilisateur (H58, T164)


def test_une_date_de_saisie_entre_la_date_reelle_et_maintenant_passe():
    reelle = MAINTENANT - timedelta(days=3)
    controler_date_saisie(reelle, reelle, MAINTENANT)
    controler_date_saisie(MAINTENANT, reelle, MAINTENANT)


def test_une_date_de_saisie_dans_le_futur_est_refusee():
    with pytest.raises(RefusMetier, match="futur"):
        controler_date_saisie(MAINTENANT + timedelta(seconds=1), MAINTENANT, MAINTENANT)


def test_une_date_de_saisie_avant_la_date_reelle_est_refusee():
    with pytest.raises(RefusMetier, match="précéder la date réelle"):
        controler_date_saisie(MAINTENANT - timedelta(seconds=1), MAINTENANT, MAINTENANT)


@pytest.mark.parametrize("valeur", ["2026-11-23T10:00", datetime(2026, 11, 23, 9, 0)])
def test_une_date_de_saisie_sans_fuseau_ou_qui_n_est_pas_une_date_est_refusee(valeur):
    with pytest.raises(RefusMetier):
        controler_date_saisie(valeur, MAINTENANT - timedelta(days=1), MAINTENANT)


def test_une_date_hors_du_calendrier_est_un_refus_pas_une_erreur():
    # À Bamako, « 0001-01-01T00:00+14:00 » serait la veille du premier jour du calendrier.
    extreme = datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=14)))
    with pytest.raises(RefusMetier, match="hors du calendrier"):
        jour_a_bamako(extreme)
    with pytest.raises(RefusMetier, match="hors du calendrier"):
        controler_date_reelle(extreme, MAINTENANT, antidater=True, antidater_long=True)


# Date libre : « annuler et remplacer » du superutilisateur, sans plafond (ADR 0020, M-18)


def test_une_date_libre_n_a_pas_de_plafond_d_antidatage():
    for jours in (3, 8, 400):
        controler_date_reelle(il_y_a(jours), MAINTENANT, libre=True, **SANS_DROIT)


def test_une_date_libre_refuse_encore_le_futur_et_l_absence_de_fuseau():
    with pytest.raises(RefusMetier, match="futur"):
        controler_date_reelle(
            MAINTENANT + timedelta(seconds=1), MAINTENANT, libre=True, **SANS_DROIT
        )
    with pytest.raises(RefusMetier, match="fuseau"):
        controler_date_reelle(datetime(2026, 1, 1), MAINTENANT, libre=True, **SANS_DROIT)
