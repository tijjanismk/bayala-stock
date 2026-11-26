"""S-9 : règle pure de la limite d'essais (ADR 0012, T157), sans base ni horloge."""

from datetime import datetime, timedelta

from metier.connexion import (
    DUREE_BLOCAGE,
    FENETRE,
    SEUIL,
    Compteur,
    apres_echec,
    est_bloque,
    est_perime,
)
from metier.dates import FUSEAU

T0 = datetime(2026, 11, 26, 9, 0, tzinfo=FUSEAU)
MINUTE = timedelta(minutes=1)


def echouer_aux_minutes(*minutes, compteur=None):
    """Un échec à chacune des minutes données après T0 ; rend le compteur et l'heure finale."""
    moment = T0
    for m in minutes:
        moment = T0 + m * MINUTE
        compteur = apres_echec(compteur, moment)
    return compteur, moment


def test_les_reglages_valides():
    assert (SEUIL, FENETRE, DUREE_BLOCAGE) == (5, 15 * MINUTE, 15 * MINUTE)


def test_aucun_compteur_ne_bloque_pas():
    assert not est_bloque(None, T0)


def test_le_premier_echec_ouvre_un_compteur():
    assert apres_echec(None, T0) == Compteur(echecs=(T0,))


def test_quatre_echecs_ne_bloquent_pas():
    compteur, moment = echouer_aux_minutes(0, 1, 2, 3)
    assert len(compteur.echecs) == 4
    assert not est_bloque(compteur, moment)


def test_le_cinquieme_echec_bloque_quinze_minutes():
    compteur, moment = echouer_aux_minutes(0, 1, 2, 3, 4)
    assert compteur.bloque_jusqu_a == moment + DUREE_BLOCAGE
    assert est_bloque(compteur, moment)
    assert est_bloque(compteur, moment + DUREE_BLOCAGE - timedelta(seconds=1))
    assert not est_bloque(compteur, moment + DUREE_BLOCAGE)


def test_les_essais_pendant_le_blocage_ne_le_prolongent_pas():
    compteur, moment = echouer_aux_minutes(0, 1, 2, 3, 4)
    assert apres_echec(compteur, moment + 10 * MINUTE) == compteur


def test_un_echec_de_plus_de_quinze_minutes_ne_compte_plus():
    compteur, _ = echouer_aux_minutes(0, 12, 13, 14, 15)  # l'échec de 0 sort à 15
    assert compteur.echecs == tuple(T0 + m * MINUTE for m in (12, 13, 14, 15))
    assert compteur.bloque_jusqu_a is None


def test_la_fenetre_glisse_cinq_echecs_en_moins_de_quinze_minutes_bloquent():
    # 7 échecs entre 12 et 18 min : le blocage tombe au 5e de la fenêtre, à 16 min.
    compteur, _ = echouer_aux_minutes(0, 12, 13, 14, 15, 16)
    assert compteur.bloque_jusqu_a == T0 + 16 * MINUTE + DUREE_BLOCAGE


def test_cinq_echecs_etales_sur_plus_de_quinze_minutes_ne_bloquent_pas():
    compteur, moment = echouer_aux_minutes(0, 4, 8, 12, 16)
    assert not est_bloque(compteur, moment)


def test_apres_le_blocage_le_compte_repart_de_zero():
    compteur, moment = echouer_aux_minutes(0, 1, 2, 3, 4)
    fin = moment + DUREE_BLOCAGE
    assert est_perime(compteur, fin)
    assert apres_echec(compteur, fin) == Compteur(echecs=(fin,))


def test_un_compteur_perime_quand_son_dernier_echec_a_quinze_minutes():
    compteur, moment = echouer_aux_minutes(0, 2)
    assert not est_perime(compteur, moment + FENETRE - timedelta(seconds=1))
    assert est_perime(compteur, moment + FENETRE)
