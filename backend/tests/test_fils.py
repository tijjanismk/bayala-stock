"""L'outil commun des tests à plusieurs connexions (S-10, T125 à T127 ; S-11, T142 à T146).

Bloqué veut dire en attente d'un verrou dans PostgreSQL, pas lent : un fil qui
dort deux fois l'ancienne attente fixe de 0,5 s n'est pas pris pour bloqué.
Et bloqué là où le test le déclare : une ligne d'une table, ou une insertion
dans une table ; deux tables (site et article) montrent qu'ailleurs, il échoue.
"""

import re
from pathlib import Path

import fils
import pytest
from django.db import connection, transaction
from fils import EnTransaction, Fil

from referentiels.models import Article, Site

DOSSIER_TESTS = Path(__file__).resolve().parent
LENT = "SELECT pg_sleep(1)"
CODE = "RIZ50"
INSERER = f"INSERT INTO referentiels_article (code, nom) VALUES ('{CODE}', 'Riz')"

# Hors de `fils.py` (et de ce fichier, qui en cite des exemples) : ni fil maison,
# ni fil jugé vivant ou mort au chronomètre.
CHRONOMETRE = re.compile(r"\bThread\b|is_alive\(|\.join\(timeout")
EXEMPTES = {"fils.py", "test_fils.py"}
UTILISATEURS = {
    "test_annulations.py",
    "test_commandes_service.py",
    "test_livraisons.py",
    "test_retours.py",
    "test_stock.py",
    "test_stock_initial.py",
    "test_stock_service.py",
    "test_transferts.py",
}


def executer(sql):
    with connection.cursor() as curseur:
        curseur.execute(sql)


def fil(sorte, sql):
    """Un fil de chaque sorte : connexion Django, ou connexion psycopg hors de Django."""
    if sorte == "django":
        return Fil(lambda: executer(sql))
    return EnTransaction(lambda curseur: curseur.execute(sql))


sortes = pytest.mark.parametrize("sorte", ["django", "psycopg"])
# Les lignes attendues doivent être validées pour que le fil les voie (T146).
concurrence = pytest.mark.django_db(transaction=True)


@sortes
@pytest.mark.django_db
def test_un_fil_lent_mais_libre_n_est_pas_pris_pour_bloque(sorte):
    autre = fil(sorte, LENT)

    # Attend la fin du fil, pas un temps fixe ; la table déclarée est indifférente ici.
    assert not autre.bloque(ligne="referentiels_site")
    assert autre.fin().erreur is None


def verrouiller_site():
    """Crée et valide un site ; rend le site et l'instruction qui verrouille sa ligne."""
    site = Site.objects.create(code="M1", nom="Magasin", nature=Site.Nature.MAGASIN)
    return site, f"SELECT id FROM referentiels_site WHERE id = {site.pk} FOR UPDATE"


@sortes
@concurrence
def test_un_fil_qui_attend_une_ligne_est_vu_bloque_sur_sa_table(sorte):
    site, prendre = verrouiller_site()
    autre = fil(sorte, prendre)

    with transaction.atomic():
        Site.objects.select_for_update().get(pk=site.pk)
        assert autre.bloque(ligne="referentiels_site")

    assert autre.fin().erreur is None


@sortes
@concurrence
@pytest.mark.parametrize(
    "declaree", [{"ligne": "referentiels_article"}, {"insertion": "referentiels_site"}]
)
def test_un_fil_qui_attend_une_ligne_ailleurs_que_declare_fait_echouer(sorte, declaree):
    site, prendre = verrouiller_site()
    autre = fil(sorte, prendre)

    with transaction.atomic():
        Site.objects.select_for_update().get(pk=site.pk)
        with pytest.raises(AssertionError, match="une ligne de referentiels_site, pas "):
            autre.bloque(**declaree)

    assert autre.fin().erreur is None


@sortes
@concurrence
def test_un_fil_qui_insere_une_cle_en_attente_est_vu_bloque_sur_sa_table(sorte):
    autre = fil(sorte, INSERER)

    with transaction.atomic():
        Article.objects.create(code=CODE, nom="Riz")  # même code, pas encore validé
        assert autre.bloque(insertion="referentiels_article")
        transaction.set_rollback(True)  # le premier renonce : le fil insère

    assert autre.fin().erreur is None
    assert Article.objects.filter(code=CODE).count() == 1


@sortes
@concurrence
@pytest.mark.parametrize(
    "declaree", [{"insertion": "referentiels_site"}, {"ligne": "referentiels_article"}]
)
def test_un_fil_qui_insere_ailleurs_que_declare_fait_echouer(sorte, declaree):
    autre = fil(sorte, INSERER)

    with transaction.atomic():
        Article.objects.create(code=CODE, nom="Riz")
        with pytest.raises(AssertionError, match="sans ligne nommée, pendant « INSERT INTO"):
            autre.bloque(**declaree)
        transaction.set_rollback(True)

    assert autre.fin().erreur is None


def test_une_attente_se_declare_sur_une_ligne_ou_une_insertion_pas_les_deux():
    for declaree in ({}, {"ligne": "a", "insertion": "b"}):
        with pytest.raises(AssertionError, match="Déclarer ligne= ou insertion="):
            Fil(lambda: None).bloque(**declaree)


@pytest.mark.django_db
def test_un_fil_ni_bloque_ni_fini_dans_le_delai_fait_echouer_le_test(monkeypatch):
    monkeypatch.setattr(fils, "DELAI", 0.2)
    autre = Fil(lambda: executer(LENT))

    with pytest.raises(AssertionError, match="n'attend aucun verrou et n'a pas fini"):
        autre.bloque(ligne="referentiels_site")

    monkeypatch.undo()
    assert autre.fin().erreur is None


def juges_au_chronometre(source):
    return CHRONOMETRE.findall(source)


def test_le_controle_attrape_un_fil_maison_et_le_chronometre():
    assert juges_au_chronometre("class Fil(threading.Thread):") == ["Thread"]
    assert juges_au_chronometre("from threading import Thread") == ["Thread"]
    assert juges_au_chronometre("self.join(timeout=0.5)") == [".join(timeout"]
    assert juges_au_chronometre("return self.is_alive()") == ["is_alive("]
    assert juges_au_chronometre("depart = threading.Barrier(2)") == []
    assert juges_au_chronometre('", ".join(noms)') == []


def test_aucun_fichier_de_tests_ne_juge_un_blocage_au_chronometre():
    fautifs = {
        fichier.name: trouves
        for fichier in sorted(DOSSIER_TESTS.glob("*.py"))
        if fichier.name not in EXEMPTES
        and (trouves := juges_au_chronometre(fichier.read_text(encoding="utf-8")))
    }
    assert fautifs == {}


def test_les_huit_fichiers_de_concurrence_passent_par_l_outil_commun():
    importent = {
        fichier.name
        for fichier in DOSSIER_TESTS.glob("test_*.py")
        if re.search(r"^from fils import ", fichier.read_text(encoding="utf-8"), re.MULTILINE)
    }
    assert importent >= UTILISATEURS
