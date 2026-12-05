"""Gestes sur les sites qui touchent deux règles de l'ADR 0023 (M-22), et fiche de la
société (ADR 0029, M-26).

- `creer_magasin` : un magasin naît avec son premier dépôt (« entrepôt » à l'écran), dans
  une seule transaction ; si l'un des deux est refusé, rien n'est écrit (B1).
- `changer_reglage` : `vend_son_stock` d'un magasin ne change que par le superutilisateur
  actif ; passer à « non » exige un stock nul, aucune ligne ouverte et un entrepôt
  (`Site.clean()`, C1). Le changement va au journal d'audit, par le déclencheur de la
  table (ADR 0005) ; l'auteur est posé pour la transaction, comme dans `commandes`.

Les refus de saisie sont des `ValidationError` (champ par champ, 422 dans l'API, comme
toute écriture des référentiels, T182) ; le refus du droit est un `RefusMetier` avec
`details["droit"]` (403).

Fiche de la société (M-26) : `lire_societe()` se passe de droit (l'en-tête des documents la
lit, A-33) ; `enregistrer_societe`, `poser_logo` et `retirer_logo` jugent eux-mêmes le droit
`referentiels.gerer_societe` (utilisateur actif), avant de lire la saisie. Le logo est jugé
par `metier.societe.controler_logo` ; son refus est une `ValidationError` sur `logo`.
"""

from django.core.exceptions import ValidationError
from django.db import connection, transaction

from audit.middleware import REGLAGE as REGLAGE_AUTEUR
from metier.erreurs import RefusMetier
from metier.referentiels import controler_droit_de_reglage
from metier.societe import DROIT_SOCIETE, controler_droit_societe, controler_logo

from .models import Site, Societe

MESSAGE_NOM_PRIS = "Ce nom existe déjà."


def nom_du_premier_depot(nom_du_magasin: str) -> str:
    """Le nom proposé pour le premier entrepôt d'un magasin (A-22, T805)."""
    return f"Entrepôt {nom_du_magasin.strip()}"[:100]


def creer_magasin(
    utilisateur, *, nom: str, vend_son_stock: bool, nom_depot: str | None = None
) -> tuple[Site, Site]:
    """Crée le magasin et son premier dépôt dans une transaction ; rend les deux.

    `nom_depot` omis : `nom_du_premier_depot(nom)`. Refus (`ValidationError`) : ceux du
    magasin sur leurs champs ; ceux du dépôt sur `nom_depot` pour son nom (doublon compris,
    même avec le nom du magasin), sur `__all__` sinon. Le droit `gerer_sites` se juge dans la
    route (porte) ou l'admin.
    """
    if not isinstance(vend_son_stock, bool):
        raise ValidationError(
            {"vend_son_stock": "Dites si ce magasin vend aussi son propre stock."}
        )
    with transaction.atomic():
        _poser_auteur(utilisateur)
        magasin = Site(nom=nom, nature=Site.Nature.MAGASIN, vend_son_stock=vend_son_stock)
        _controler(magasin)
        magasin.save()
        depot = Site(
            nom=nom_du_premier_depot(nom) if nom_depot is None else nom_depot,
            nature=Site.Nature.DEPOT,
            magasin=magasin,
        )
        try:
            _controler(depot)
        except ValidationError as erreur:
            if not hasattr(erreur, "error_dict"):
                raise
            raise ValidationError(
                {
                    ("nom_depot" if champ == "nom" else champ): messages
                    for champ, messages in erreur.error_dict.items()
                }
            ) from None
        depot.save()
    return magasin, depot


def changer_reglage(utilisateur, site: Site | int, vend_son_stock: bool) -> Site:
    """Change `vend_son_stock` d'un magasin ; la même valeur n'écrit rien.

    Erreurs : `RefusMetier` (site inconnu ; droit : `details["droit"]`), `ValidationError`
    (entrepôt, ou passage à « non » refusé par `Site.clean()`)."""
    site_id = site.pk if isinstance(site, Site) else site
    with transaction.atomic():
        trouve = Site.objects.select_for_update().filter(pk=site_id).first()
        if trouve is None:
            raise RefusMetier("Site inconnu.")
        avant = trouve.vend_son_stock
        trouve.vend_son_stock = vend_son_stock
        juger_reglage(utilisateur, trouve, avant)
        if trouve.vend_son_stock == avant:
            return trouve
        trouve.full_clean()
        _poser_auteur(utilisateur)
        trouve.save(update_fields=["vend_son_stock"])
    return trouve


def juger_reglage(utilisateur, site: Site, avant: bool | None) -> None:
    """Le droit de changer le réglage : rien à juger s'il ne change pas, ni pour un
    entrepôt (`Site.clean()` refuse qu'il en ait un) ; sinon le superutilisateur actif seul."""
    if site.nature != Site.Nature.MAGASIN or site.vend_son_stock == avant:
        return
    if site.vend_son_stock is None:
        raise ValidationError({"vend_son_stock": "Ce champ ne peut pas être vide."})
    controler_droit_de_reglage(utilisateur.is_superuser and utilisateur.is_active)


def _controler(site: Site) -> None:
    """`full_clean()`, le doublon de nom dit en mots (comme la route des sites, A-1)."""
    try:
        site.full_clean()
    except ValidationError as erreur:
        if hasattr(erreur, "error_dict") and any(
            e.code == "unique" for e in erreur.error_dict.get("nom", ())
        ):
            erreur.error_dict["nom"] = [ValidationError(MESSAGE_NOM_PRIS, code="unique")]
        raise


def _poser_auteur(utilisateur) -> None:
    """Auteur du journal d'audit pour la transaction (T82) ; hors requête aussi."""
    if utilisateur is not None and utilisateur.pk is not None:
        with connection.cursor() as curseur:
            curseur.execute(
                "SELECT set_config(%s, %s, true)", [REGLAGE_AUTEUR, str(utilisateur.pk)]
            )


# Fiche de la société (ADR 0029, M-26).

MESSAGE_FICHE_D_ABORD = "Enregistrez d'abord le nom de la société, puis son logo."


def lire_societe() -> Societe | None:
    """La fiche de la société, ou `None` tant qu'elle n'est pas enregistrée ; sans droit à
    juger (l'en-tête des documents la lit). Le logo est rendu en `bytes` (ou `None`)."""
    societe = Societe.objects.filter(pk=Societe.ID_UNIQUE).first()
    if societe is not None and societe.logo is not None:
        societe.logo = bytes(societe.logo)
    return societe


def enregistrer_societe(
    utilisateur, *, nom: str, adresse: str = "", telephone: str = "", nif: str = "", rccm: str = ""
) -> Societe:
    """Crée la fiche ou la modifie (nom obligatoire, le reste peut être vide) ; les textes
    sont pris sans les espaces des bords. Le logo n'est pas touché.

    Refus : `RefusMetier` sans le droit (`details["droit"]`) ; `ValidationError` champ par
    champ (nom vide, texte trop long)."""
    _juger_droit(utilisateur)
    with transaction.atomic():
        societe = _fiche_verrouillee() or Societe(pk=Societe.ID_UNIQUE)
        champs = {
            "nom": nom,
            "adresse": adresse,
            "telephone": telephone,
            "nif": nif,
            "rccm": rccm,
        }
        for champ, valeur in champs.items():
            setattr(societe, champ, (valeur or "").strip())
        societe.full_clean()
        _poser_auteur(utilisateur)
        if societe._state.adding:
            societe.save(force_insert=True)
        else:
            societe.save(update_fields=list(champs))
    return lire_societe()


def poser_logo(utilisateur, contenu: bytes) -> Societe:
    """Pose ou remplace le logo, après `controler_logo` ; le type gardé est celui lu dans
    les octets. La fiche doit exister (son nom est obligatoire).

    Refus : `RefusMetier` sans le droit ; `ValidationError` sur `logo` (logo refusé, ou
    fiche pas encore enregistrée)."""
    _juger_droit(utilisateur)
    try:
        type_, _largeur, _hauteur = controler_logo(bytes(contenu))
    except RefusMetier as refus:
        raise ValidationError({"logo": refus.message}) from refus
    with transaction.atomic():
        societe = _fiche_verrouillee()
        if societe is None:
            raise ValidationError({"logo": MESSAGE_FICHE_D_ABORD})
        societe.logo, societe.logo_type = bytes(contenu), type_
        _poser_auteur(utilisateur)
        societe.save(update_fields=["logo", "logo_type"])
    return lire_societe()


def retirer_logo(utilisateur) -> Societe | None:
    """Retire le logo ; sans fiche ou sans logo, rien ne s'écrit. Refus : `RefusMetier` sans
    le droit."""
    _juger_droit(utilisateur)
    with transaction.atomic():
        societe = _fiche_verrouillee()
        if societe is not None and societe.logo is not None:
            societe.logo, societe.logo_type = None, ""
            _poser_auteur(utilisateur)
            societe.save(update_fields=["logo", "logo_type"])
    return lire_societe()


def _juger_droit(utilisateur) -> None:
    controler_droit_societe(
        utilisateur is not None and utilisateur.is_active and utilisateur.has_perm(DROIT_SOCIETE)
    )


def _fiche_verrouillee() -> Societe | None:
    return Societe.objects.select_for_update().filter(pk=Societe.ID_UNIQUE).first()
