"""Fils des tests à plusieurs connexions (S-10, T125 à T127 ; S-11, T142 à T145).

Un fil est bloqué quand PostgreSQL le montre en attente d'un verrou
(`pg_stat_activity.wait_event_type = 'Lock'`), jamais parce qu'il vit encore
après un temps fixe : sous charge, un fil lent n'est pas un fil bloqué.
Seul ce module crée des fils ; `test_fils.py` le vérifie.

Chaque attente déclare aussi où elle a lieu, et `bloque()` le vérifie (S-11) :
- `ligne=table` : le fil attend une ligne verrouillée de cette table ; PostgreSQL
  la nomme par le verrou `tuple` qu'il accorde au fil avant de le faire attendre ;
- `insertion=table` : le fil attend sans verrou `tuple`, pendant une instruction
  `INSERT INTO table` ; c'est la signature d'un contrôle d'unicité (index unique,
  `ON CONFLICT`) qui attend la transaction ayant écrit la même clé.
Limite de cette seconde preuve : `pg_stat_activity.query` ne montre que
l'instruction du plus haut niveau. Elle prouve que le fil attend pendant une
insertion dans la table et pas sur une ligne ; elle ne nomme pas l'index, et une
attente dans un déclencheur de cette insertion s'y montre sous le même nom.
"""

import re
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
    """Ce que la connexion `pid` attend à l'instant, vu par PostgreSQL (T126, T143).

    Rend (type d'attente, tables des verrous `tuple` accordés, instruction en cours).
    Lu par la connexion Django du test : dans une transaction, `pg_stat_activity`
    garde le premier coup d'œil, d'où `pg_stat_clear_snapshot()` à chaque lecture.
    """
    with connection.cursor() as curseur:
        curseur.execute("SELECT pg_stat_clear_snapshot()")
        curseur.execute("SELECT wait_event_type, query FROM pg_stat_activity WHERE pid = %s", [pid])
        ligne = curseur.fetchone()
        if ligne is None:
            return None, [], ""
        curseur.execute(
            "SELECT relation::regclass::text FROM pg_locks "
            "WHERE pid = %s AND locktype = 'tuple' AND granted ORDER BY 1",
            [pid],
        )
        tuples = [table for (table,) in curseur.fetchall()]
    return ligne[0], tuples, ligne[1] or ""


def conforme(tuples, instruction, ligne, insertion):
    """Vrai si l'attente vue est celle déclarée (T142, T143)."""
    if ligne is not None:
        return tuples == [ligne]
    insere = re.match(rf'\s*INSERT\s+INTO\s+"?{re.escape(insertion)}"?[\s(]', instruction, re.I)
    return not tuples and insere is not None


def decrire(tuples, instruction):
    if tuples:
        return "une ligne de " + ", ".join(tuples)
    return "sans ligne nommée, pendant « " + " ".join(instruction.split())[:80] + " »"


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

    def bloque(self, *, ligne=None, insertion=None):
        """Démarre le fil ; vrai s'il attend un verrou là où on le déclare, faux s'il a
        fini sans en attendre ; échoue s'il attend ailleurs (T142 à T144).

        `ligne=table` : il attend une ligne de cette table ; `insertion=table` : il
        attend pendant une insertion dans cette table (docstring du module).
        """
        assert (ligne is None) != (insertion is None), "Déclarer ligne= ou insertion=."
        attendu = f"une ligne de {ligne}" if ligne else f"une insertion dans {insertion}"
        self.start()
        limite = time.monotonic() + DELAI
        vu = None  # attente non conforme déjà vue une fois : relue avant d'échouer (T144)
        while time.monotonic() < limite:
            if not self.is_alive():
                return False
            if self.pid is not None:
                type_attente, tuples, instruction = attente(self.pid)
                if type_attente == "Lock":
                    if conforme(tuples, instruction, ligne, insertion):
                        return True
                    decrite = decrire(tuples, instruction)
                    if vu is not None:
                        raise AssertionError(f"Le fil attend {decrite}, pas {attendu}.")
                    vu = decrite
                else:
                    vu = None  # la relecture suit immédiatement l'attente non conforme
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
