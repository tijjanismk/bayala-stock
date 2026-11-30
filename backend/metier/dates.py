"""Dates réelles : jamais de futur, antidatage borné par deux droits, ordre des gestes liés.

Les jours se comptent en jours du calendrier à Bamako (T23, T41) ; l'heure
présente est donnée par l'appelant.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from .erreurs import RefusMetier

FUSEAU = ZoneInfo("Africa/Bamako")
JOURS_ANTIDATER = 2  # droit stock.antidater : veille et avant-veille (H35)
JOURS_ANTIDATER_LONG = 7  # droit stock.antidater_long : sept jours (H35, T34)


def _exiger_fuseau(moment: datetime, nom: str) -> None:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise RefusMetier(f"La date « {nom} » doit porter son fuseau horaire.")


def jour_a_bamako(moment: datetime) -> date:
    """Le jour du calendrier à Bamako d'un instant muni de son fuseau."""
    _exiger_fuseau(moment, "instant")
    try:
        return moment.astimezone(FUSEAU).date()
    except OverflowError:  # « 0001-01-01T00:00+14:00 » : la veille n'existe pas
        raise RefusMetier("Cette date est hors du calendrier.") from None


def controler_date_reelle(
    date_reelle: datetime,
    maintenant: datetime,
    *,
    antidater: bool,
    antidater_long: bool,
    libre: bool = False,
) -> None:
    """Refuse le futur et l'antidatage que les droits de l'utilisateur ne couvrent pas.

    `libre` : aucun plafond d'antidatage, seul le futur est refusé. Réservé par l'appelant à
    « annuler et remplacer » du superutilisateur (ADR 0020, M-18)."""
    _exiger_fuseau(date_reelle, "date réelle")
    _exiger_fuseau(maintenant, "maintenant")
    if date_reelle > maintenant:
        raise RefusMetier("La date réelle ne peut pas être dans le futur.")
    if libre:
        return

    jours = (jour_a_bamako(maintenant) - jour_a_bamako(date_reelle)).days
    if jours == 0:
        return
    if jours > JOURS_ANTIDATER_LONG:
        raise RefusMetier(
            f"La date réelle ne remonte pas à plus de {JOURS_ANTIDATER_LONG} jours.",
            jours=jours,
        )
    if jours > JOURS_ANTIDATER:
        if not antidater_long:
            raise RefusMetier(
                f"Dater de plus de {JOURS_ANTIDATER} jours en arrière demande le droit "
                "« antidater long ».",
                jours=jours,
            )
        return
    if not (antidater or antidater_long):
        raise RefusMetier(
            "Dater un jour précédent demande le droit « antidater ».",
            jours=jours,
        )


def controler_date_saisie(
    date_saisie: datetime, date_reelle: datetime, maintenant: datetime
) -> None:
    """Bornes d'une date de saisie donnée par un superutilisateur (H58, T164) : ni dans
    le futur, ni avant la date réelle du geste. Qui peut la donner est jugé ailleurs."""
    if not isinstance(date_saisie, datetime):
        raise RefusMetier("La date de saisie est une date et une heure.")
    _exiger_fuseau(date_saisie, "date de saisie")
    _exiger_fuseau(date_reelle, "date réelle")
    _exiger_fuseau(maintenant, "maintenant")
    if date_saisie > maintenant:
        raise RefusMetier("La date de saisie ne peut pas être dans le futur.")
    if date_saisie < date_reelle:
        raise RefusMetier("La date de saisie ne peut pas précéder la date réelle.")


def controler_ordre(
    date_geste: datetime, date_parent: datetime, *, geste: str, parent: str
) -> None:
    """Un geste n'est pas daté avant le geste dont il dépend ; l'égalité est permise (H45)."""
    _exiger_fuseau(date_geste, geste)
    _exiger_fuseau(date_parent, parent)
    if date_geste < date_parent:
        raise RefusMetier(
            f"La date de « {geste} » ne peut pas précéder celle de « {parent} ».",
            geste=geste,
            parent=parent,
        )


def debut_du_jour_a_bamako(jour: date) -> datetime:
    """Minuit au début du jour `jour` à Bamako (T23) : « stock au jour J » compte les
    mouvements dont la date réelle précède le début du jour J + 1 (M-11)."""
    if isinstance(jour, datetime) or not isinstance(jour, date):
        raise RefusMetier("Un jour se donne en date du calendrier, sans heure.")
    return datetime(jour.year, jour.month, jour.day, tzinfo=FUSEAU)
