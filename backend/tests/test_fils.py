"""L'outil commun des tests à plusieurs connexions (S-10, T125 à T127).

Bloqué veut dire en attente d'un verrou dans PostgreSQL, pas lent : un fil qui
dort deux fois l'ancienne attente fixe de 0,5 s n'est pas pris pour bloqué.
"""

import re
from pathlib import Path

import fils
import pytest
from django.db import connection
from fils import EnTransaction, Fil

DOSSIER_TESTS = Path(__file__).resolve().parent
LENT = "SELECT pg_sleep(1)"
VERROU = 4242  # verrou consultatif ; propre à la base, donc à chaque processus de xdist
PRENDRE = f"SELECT pg_advisory_xact_lock({VERROU})"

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


@sortes
@pytest.mark.django_db
def test_un_fil_lent_mais_libre_n_est_pas_pris_pour_bloque(sorte):
    autre = fil(sorte, LENT)

    assert not autre.bloque()  # attend la fin du fil, pas un temps fixe
    assert autre.fin().erreur is None


@sortes
@pytest.mark.django_db
def test_un_fil_qui_attend_un_verrou_est_vu_bloque(sorte):
    autre = fil(sorte, PRENDRE)

    # Verrou de session : la transaction du test, annulée à sa fin, ne le garderait pas.
    executer(f"SELECT pg_advisory_lock({VERROU})")
    try:
        assert autre.bloque()
    finally:
        executer(f"SELECT pg_advisory_unlock({VERROU})")

    assert autre.fin().erreur is None


@pytest.mark.django_db
def test_un_fil_ni_bloque_ni_fini_dans_le_delai_fait_echouer_le_test(monkeypatch):
    monkeypatch.setattr(fils, "DELAI", 0.2)
    autre = Fil(lambda: executer(LENT))

    with pytest.raises(AssertionError, match="n'attend aucun verrou et n'a pas fini"):
        autre.bloque()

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
