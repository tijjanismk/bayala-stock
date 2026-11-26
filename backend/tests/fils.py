"""Fils des tests à plusieurs connexions (S-10, T125 à T127).

Un fil est bloqué quand PostgreSQL le montre en attente d'un verrou
(`pg_stat_activity.wait_event_type = 'Lock'`), jamais parce qu'il vit encore
après un temps fixe : sous charge, un fil lent n'est pas un fil bloqué.
Seul ce module crée des fils ; `test_fils.py` le vérifie.
"""

import threading
import time

import psycopg
from django.db import connection

DELAI = 15  # secondes : un fil ni bloqué ni fini dans ce délai fait échouer le test (T127)
GARDE = "SET lock_timeout = '10s'"  # un fil bloqué échoue au lieu de pendre


def connexion():
    """Une seconde connexion à la base de test, hors de Django, avec un délai de garde."""
    reglages = connection.settings_dict
    autre = psycopg.connect(
        dbname=reglages["NAME"],
        user=reglages["USER"],
        password=reglages["PASSWORD"],
        host=reglages["HOST"],
        port=reglages["PORT"],
    )
    autre.execute(GARDE)
    autre.commit()
    return autre


def attente(pid):
    """Ce que la connexion `pid` attend à l'instant, vu par PostgreSQL (T126).

    Lu par la connexion Django du test : dans une transaction, `pg_stat_activity`
    garde le premier coup d'œil, d'où `pg_stat_clear_snapshot()` à chaque lecture.
    """
    with connection.cursor() as curseur:
        curseur.execute("SELECT pg_stat_clear_snapshot()")
        curseur.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", [pid])
        ligne = curseur.fetchone()
    return ligne[0] if ligne else None


class Fil(threading.Thread):
    """Appelle une fonction dans une seconde connexion Django ; garde le résultat ou l'erreur."""

    def __init__(self, fonction):
        super().__init__(daemon=True)
        self.fonction = fonction
        self.resultat = None
        self.erreur = None
        self.pid = None  # connexion PostgreSQL du fil, connue avant qu'il agisse

    def run(self):
        try:
            with connection.cursor() as curseur:
                curseur.execute(GARDE)
                curseur.execute("SELECT pg_backend_pid()")
                (self.pid,) = curseur.fetchone()
            self.resultat = self.fonction()
        except Exception as erreur:  # rendue au test principal
            self.erreur = erreur
        finally:
            connection.close()

    def bloque(self):
        """Démarre le fil ; vrai s'il attend un verrou, faux s'il a fini sans en attendre."""
        self.start()
        limite = time.monotonic() + DELAI
        while time.monotonic() < limite:
            if not self.is_alive():
                return False
            if self.pid is not None and attente(self.pid) == "Lock":
                return True
            time.sleep(0.01)
        raise AssertionError(f"Le fil n'attend aucun verrou et n'a pas fini en {DELAI} s.")

    def fin(self):
        """Attend la fin du fil et le rend."""
        self.join(timeout=DELAI)
        assert not self.is_alive(), f"Le fil n'a pas fini en {DELAI} s."
        return self


class EnTransaction(Fil):
    """Passe un curseur à la fonction dans une transaction d'une connexion hors de Django,
    validée à la fin, annulée sur erreur ; garde le résultat ou l'erreur levée."""

    def run(self):
        conn = connexion()
        try:
            self.pid = conn.info.backend_pid
            with conn.cursor() as curseur:
                self.resultat = self.fonction(curseur)
            conn.commit()
        except Exception as erreur:  # rendue au test principal
            self.erreur = erreur
            conn.rollback()
        finally:
            conn.close()
