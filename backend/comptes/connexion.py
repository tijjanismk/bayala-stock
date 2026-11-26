"""Limite d'essais de connexion, pour l'API comme pour `/admin` (ADR 0012, S-9).

Le module d'authentification refuse un identifiant bloqué, même avec le bon
mot de passe ; les signaux de Django comptent les échecs et effacent le
compteur au succès. La règle (seuil, fenêtre, durée) est dans `metier.connexion`.

Le compteur se retrouve par l'empreinte de l'identifiant mis en majuscules par
PostgreSQL, comme l'index unique de S-7 : « awa » et « AWA » partagent le même.
L'empreinte est un HMAC-SHA256 à la clé `SECRET_KEY` (T156) : un mot de passe
tapé dans le champ identifiant ne se retrouve pas par dictionnaire.
"""

from datetime import datetime

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import salted_hmac

from comptes.models import EchecConnexion, Utilisateur
from metier.connexion import FENETRE, Compteur, apres_echec, est_bloque

SEL = "bayala.comptes.EchecConnexion"


def saisie_acceptable(texte: str) -> bool:
    """Faux pour un texte que PostgreSQL ou le hachage refuseraient.

    Un caractère nul ou une moitié de paire UTF-16 (« \\ud800 ») ferait
    répondre 500 ; la connexion les traite comme de mauvais identifiants.
    """
    if "\x00" in texte:
        return False
    try:
        texte.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def empreinte(identifiant) -> str | None:
    """Empreinte de l'identifiant sans la casse ; None pour une saisie illisible ou vide."""
    if not isinstance(identifiant, str) or not identifiant or not saisie_acceptable(identifiant):
        return None
    with connection.cursor() as curseur:
        curseur.execute("SELECT upper(%s)", [identifiant])
        (majuscules,) = curseur.fetchone()
    return salted_hmac(SEL, majuscules, algorithm="sha256").hexdigest()


def _compteur(ligne: EchecConnexion | None) -> Compteur | None:
    if ligne is None or not ligne.echecs:
        return None
    return Compteur(tuple(datetime.fromisoformat(t) for t in ligne.echecs), ligne.bloque_jusqu_a)


def identifiant_bloque(identifiant) -> bool:
    cle = empreinte(identifiant)
    if cle is None:
        return False
    ligne = EchecConnexion.objects.filter(empreinte=cle).first()
    return est_bloque(_compteur(ligne), timezone.now())


def purger(maintenant) -> None:
    """Efface les compteurs périmés : blocage fini, ou dernier échec de plus de 15 minutes.

    Même condition que `metier.connexion.est_perime`, écrite en SQL.
    """
    EchecConnexion.objects.filter(
        Q(bloque_jusqu_a__lte=maintenant)
        | Q(bloque_jusqu_a__isnull=True, dernier_echec__lte=maintenant - FENETRE)
    ).delete()


def noter_echec(identifiant) -> None:
    """Un échec de plus pour cet identifiant, existant ou non.

    La ligne est créée si besoin (`ON CONFLICT DO NOTHING`), puis verrouillée :
    deux échecs simultanés comptent pour deux.
    """
    cle = empreinte(identifiant)
    if cle is None:
        return
    maintenant = timezone.now()
    with transaction.atomic():
        purger(maintenant)
        EchecConnexion.objects.bulk_create(
            [EchecConnexion(empreinte=cle, echecs=[], dernier_echec=maintenant)],
            ignore_conflicts=True,
        )
        ligne = EchecConnexion.objects.select_for_update().get(empreinte=cle)
        compteur = apres_echec(_compteur(ligne), maintenant)
        ligne.echecs = [t.isoformat() for t in compteur.echecs]
        ligne.dernier_echec = compteur.echecs[-1]
        ligne.bloque_jusqu_a = compteur.bloque_jusqu_a
        ligne.save(update_fields=["echecs", "dernier_echec", "bloque_jusqu_a"])


def oublier(identifiant) -> None:
    cle = empreinte(identifiant)
    if cle is not None:
        EchecConnexion.objects.filter(empreinte=cle).delete()


class AuthentificationLimitee(ModelBackend):
    """`ModelBackend` qui refuse un identifiant bloqué avant de regarder le mot de passe.

    `PermissionDenied` arrête la recherche des modules ; Django envoie alors
    `user_login_failed`, qui ne prolonge pas le blocage (T157).
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(Utilisateur.USERNAME_FIELD)
        if identifiant_bloque(username):
            raise PermissionDenied
        return super().authenticate(request, username=username, password=password, **kwargs)


def _apres_echec(sender, credentials, **kwargs):
    noter_echec(credentials.get(Utilisateur.USERNAME_FIELD))


def _apres_connexion(sender, user, **kwargs):
    oublier(user.get_username())


def brancher_signaux() -> None:
    user_login_failed.connect(_apres_echec, dispatch_uid="comptes.connexion.echec")
    user_logged_in.connect(_apres_connexion, dispatch_uid="comptes.connexion.succes")
