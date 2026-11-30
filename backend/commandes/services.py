"""Services qui créent et modifient une commande (M-6 ; H6, H36, H51 ; ADR 0007, 0008).

Création (`creer_commande`), dans cet ordre (comme les gestes de stock, T72, T77) :
1. clé déjà connue : même auteur, la commande est rendue sans rien écrire ; autre
   auteur, `CleDejaUtilisee` (ADR 0007) ; ce rejeu passe avant tout contrôle ;
2. droit `commandes.saisir_commande` (`RefusMetier` avec `details["droit"]` ; un
   utilisateur inactif n'a aucun droit) ; clé qui n'est pas un UUID refusée ;
3. saisie : magasin dans le périmètre en écriture (`exiger_site`, ADR 0002),
   date réelle (H35 avec les droits `stock.antidater` et `stock.antidater_long`,
   sans B7 : une commande ne bouge pas de stock), lignes lues une à une (id
   d'article entier, article une fois, quantité par `lire_quantite`), au moins
   une ligne (H51) ; date de saisie donnée par un superutilisateur seul (H58,
   `controler_date_saisie`), sans route ni écran ;
4. dans une transaction : verrou partagé du client, du magasin, puis des articles
   triés (`FOR SHARE`, T81) : un archivage simultané attend la fin de la création ;
   client archivé, dépôt refusés ; articles inconnus ou archivés refusés ligne par
   ligne (`details["lignes"]`, clés de T74) ;
5. insertion de la commande (la base pose `date_saisie`, sauf celle d'un
   superutilisateur, déclencheur de `commandes/0005`), puis de ses lignes ; ni
   l'une ni les autres ne vont au journal (ADR 0005, T80).

Modification (`ajouter_ligne`, `changer_quantite`, `retirer_ligne`) : droit, puis
`verrouiller_commande` (la porte commune à tout geste sur une commande, M-7 à M-9
compris : `FOR UPDATE` d'abord, ADR 0008, B10), puis `refuser_si_figee` (la base le
refuse aussi). Chaque modification va au journal, avec avant et après.

L'auteur du journal est posé pour la transaction (`set_config(..., true)`, T82) :
dans une requête, le middleware l'a déjà posé au même utilisateur et rien ne
change ; hors requête (console, test), le service signe quand même ses écritures.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import DecimalField, Max, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from audit.middleware import REGLAGE as REGLAGE_AUTEUR
from comptes.perimetre import SiteArchive, SiteNonAutorise, exiger_site
from metier.commandes import (
    controler_article_une_fois,
    controler_au_moins_une_ligne,
    controler_magasin,
    controler_retour,
    controler_retrait_de_ligne,
    lire_reference,
    reste_a_livrer,
)
from metier.dates import controler_date_reelle, controler_date_saisie
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from metier.referentiels import controler_utilisable
from referentiels.models import Article, Client, Site
from stock.gestes import exiger_droit
from stock.models import QUANTITE
from stock.services import CleDejaUtilisee

from .models import (
    Annulation,
    Commande,
    LigneAnnulation,
    LigneCommande,
    LigneLivraison,
    LigneRetour,
    Livraison,
)

DROIT = "commandes.saisir_commande"
GESTE = "de saisir ou de modifier une commande"
CONTRAINTE_CLE = "commandes_commande_cle_unique"
REGLAGE_NAISSANTE = "bayala.commande_naissante"  # lu par audit_journaliser() (T80)

__all__ = [
    "CleDejaUtilisee",
    "CommandeFigee",
    "Creation",
    "LigneDemandee",
    "ajouter_ligne",
    "changer_quantite",
    "changer_reference",
    "commande_deja_enregistree",
    "creer_commande",
    "figer_et_solder",
    "lignes_dans_la_livraison",
    "lignes_dans_le_reste",
    "lignes_par_site_dans_le_reste",
    "GroupeDeLignes",
    "refuser_si_figee",
    "restes_a_livrer",
    "retirer_ligne",
    "sommes_annulees",
    "sommes_livrees",
    "sommes_reprises",
    "sommes_retournees",
    "verrouiller_commande",
]


@dataclass(frozen=True)
class LigneDemandee:
    """Une ligne saisie, telle quelle : l'id de l'article (entier) et la quantité
    (chaîne, entier ou `Decimal`, lue par `lire_quantite`)."""

    article: object
    quantite: object


@dataclass(frozen=True)
class Creation:
    """Ce que rend la création : la commande relue en base, et si elle existait déjà."""

    commande: Commande
    deja_enregistree: bool


class CommandeFigee(RefusMetier):
    """Modification d'une commande figée (H6, ADR 0008) ; l'API la rend en 409 (T192)."""


class _DejaEnregistree(Exception):
    """Sort de la transaction la commande trouvée en cours de route : rien n'est gardé."""

    def __init__(self, creation: Creation):
        super().__init__()
        self.creation = creation


def _est_id(valeur: object) -> bool:
    """Un id est un entier, jamais un booléen ni une chaîne (comme `stock/gestes`)."""
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def _identifiant(valeur: object, inconnu: str) -> int:
    if not _est_id(valeur):
        raise RefusMetier(inconnu)
    return valeur


def _poser_reglage(nom: str, valeur: str) -> None:
    """Réglage de session local à la transaction en cours (défait avec elle)."""
    with connection.cursor() as curseur:
        curseur.execute("SELECT set_config(%s, %s, true)", [nom, valeur])


def commande_deja_enregistree(utilisateur, cle: object) -> Creation | None:
    """La commande de cette clé si elle existe, ou `None` ; `CleDejaUtilisee` si elle est
    d'un autre auteur (ADR 0007). Une clé qui n'est pas un UUID, ou un utilisateur
    inactif, n'est pas relu : le contrôle qui suit les refuse."""
    if not isinstance(cle, UUID) or not utilisateur.is_authenticated or not utilisateur.is_active:
        return None
    commande = Commande.objects.filter(cle=cle).first()
    if commande is None:
        return None
    if commande.auteur_id != utilisateur.pk:
        raise CleDejaUtilisee()
    return Creation(commande, deja_enregistree=True)


def creer_commande(
    utilisateur,
    *,
    client: Client | int,
    magasin: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: list[LigneDemandee],
    reference: object = None,
    maintenant: datetime | None = None,
    date_saisie: datetime | None = None,
) -> Creation:
    """Crée la commande et ses lignes, ou lève l'erreur qui dit pourquoi.

    `reference` : texte libre de 50 caractères au plus, bords retirés, vide → aucune
    (ADR 0019).
    `date_saisie` : réservée à un superutilisateur (reprise de données, réparation ;
    H58) ; absente, la base pose l'heure de l'insertion.

    Erreurs : `RefusMetier` (droit absent : `details["droit"]` ; saisie refusée :
    `details["lignes"]` pour les lignes), `SiteNonAutorise` (403),
    `CleDejaUtilisee` (409).
    """
    deja = commande_deja_enregistree(utilisateur, cle)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT, GESTE)
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")

    site = exiger_site(utilisateur, magasin)
    instant = maintenant or timezone.now()
    controler_date_reelle(
        date_reelle,
        instant,
        antidater=utilisateur.has_perm("stock.antidater"),
        antidater_long=utilisateur.has_perm("stock.antidater_long"),
    )
    if date_saisie is not None:
        if not utilisateur.is_superuser:  # inactif : refusé plus haut
            raise RefusMetier(
                "Seul un superutilisateur donne la date de saisie d'une commande (H58)."
            )
        controler_date_saisie(date_saisie, date_reelle, instant)
    client_id = _identifiant(client.pk if isinstance(client, Client) else client, "Client inconnu.")
    texte = lire_reference(reference)
    lues = _lire_lignes(list(lignes), site.pk)

    try:
        with transaction.atomic():
            return _creer(
                utilisateur, client_id, site.pk, date_reelle, cle, lues, date_saisie, texte
            )
    except _DejaEnregistree as trouvee:
        return trouvee.creation


def _lire_lignes(lignes: list, site_id: int) -> list[tuple[int, int, Decimal]]:
    """Lit les lignes en (rang, id de l'article, quantité) ; réunit tous les refus :
    ligne mal formée ou article inconnu, article en double (H36), quantité refusée."""
    controler_au_moins_une_ligne(len(lignes))
    articles = Article.objects.in_bulk(
        {
            ligne.article
            for ligne in lignes
            if isinstance(ligne, LigneDemandee) and _est_id(ligne.article)
        }
    )
    refus: list[dict] = []
    lues: list[tuple[int, int, Decimal]] = []
    vus: set[int] = set()
    for rang, ligne in enumerate(lignes, start=1):
        article = None
        if isinstance(ligne, LigneDemandee) and _est_id(ligne.article):
            article = articles.get(ligne.article)
        try:
            if article is None:
                raise RefusMetier("Article inconnu.")
            controler_article_une_fois(article.pk, vus)
            vus.add(article.pk)
            lues.append((rang, article.pk, lire_quantite(ligne.quantite)))
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, article, site_id, erreur))
    _lever(refus)
    return lues


def _creer(
    utilisateur,
    client_id: int,
    site_id: int,
    date_reelle: datetime,
    cle: UUID,
    lues: list[tuple[int, int, Decimal]],
    date_saisie: datetime | None,
    reference: str | None,
) -> Creation:
    clients = _verrouiller(Client, {client_id})
    if client_id not in clients:
        raise RefusMetier("Client inconnu.")
    client = clients[client_id]
    site = _verrouiller(Site, {site_id}).get(site_id)
    if site is None:
        raise SiteNonAutorise()
    if site.archive:  # archivé entre le contrôle et le verrou (T130)
        raise SiteArchive()
    articles = _verrouiller(Article, {article for _, article, _ in lues})
    controler_utilisable(client.archive, str(client))
    controler_magasin(site.nature == Site.Nature.MAGASIN, str(site))

    refus = []
    for rang, article_id, _ in lues:
        article = articles.get(article_id)
        try:
            if article is None:
                raise RefusMetier("Article inconnu.")
            controler_utilisable(article.archive, str(article))
        except RefusMetier as erreur:
            refus.append(_refus_de_ligne(rang, article, site_id, erreur))
    _lever(refus)

    _poser_reglage(REGLAGE_AUTEUR, str(utilisateur.pk))
    try:
        with transaction.atomic():
            commande = Commande.objects.create(
                client_id=client_id,
                magasin_id=site_id,
                auteur=utilisateur,
                date_reelle=date_reelle,
                cle=cle,
                reference=reference,
                **({} if date_saisie is None else {"date_saisie": date_saisie}),
            )
    except IntegrityError as erreur:
        if _contrainte(erreur) != CONTRAINTE_CLE:
            raise
        # Même clé envoyée en même temps : l'index unique a fait attendre ce second
        # envoi, qui relit la commande enregistrée (ou apprend qu'elle est à un autre).
        deja = commande_deja_enregistree(utilisateur, cle)
        if deja is None:
            raise
        raise _DejaEnregistree(deja) from None

    LigneCommande.objects.bulk_create(
        LigneCommande(commande=commande, article_id=article_id, quantite=quantite)
        for _, article_id, quantite in lues
    )
    # Les lignes suivantes, même dans cette transaction, sont des modifications (T80).
    _poser_reglage(REGLAGE_NAISSANTE, "")
    return Creation(Commande.objects.get(pk=commande.pk), deja_enregistree=False)


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def _verrouiller(modele, ids: set[int]) -> dict:
    """Verrou partagé (`FOR SHARE`), trié par id, puis lecture de ce qui existe (T70)."""
    with connection.cursor() as curseur:
        curseur.execute(
            f"SELECT id FROM {modele._meta.db_table} WHERE id = ANY(%s) ORDER BY id FOR SHARE",
            [sorted(ids)],
        )
        trouves = [ligne[0] for ligne in curseur.fetchall()]
    return modele.objects.in_bulk(trouves)


def _refus_de_ligne(rang: int, article: Article | None, site_id: int, erreur: RefusMetier) -> dict:
    """Mêmes clés que les refus de ligne du stock (T74, `stock/gestes`)."""
    return {
        "rang": rang,
        "article_id": article.pk if article else None,
        "code": article.code if article else None,
        "nom": article.nom if article else None,
        "site_id": site_id,
        "en_transit": False,
        "message": erreur.message,
        "disponible": None,
        "manque": None,
        "present_suffit": None,
    }


def _lever(refus: list[dict]) -> None:
    if refus:
        refus.sort(key=lambda ligne: ligne["rang"])
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)


# La porte de tout geste sur une commande existante (ADR 0008, B10).


def verrouiller_commande(utilisateur, commande: Commande | int) -> Commande:
    """Verrouille la commande (`SELECT … FOR UPDATE`), en premier, puis exige son magasin
    dans le périmètre en écriture ; pose l'auteur du journal et vide
    `bayala.commande_naissante` pour la transaction : tout ce qui suit est journalisé.

    À appeler dans une transaction ouverte, droit du geste déjà jugé ; c'est la porte
    de M-7, M-8 et M-9 avant de poser `figee_le` (ADR 0008). Ne juge pas l'état figé
    (`refuser_si_figee`). Erreurs : `RefusMetier` (« Commande inconnue. »),
    `SiteNonAutorise`.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("verrouiller_commande s'appelle dans une transaction.")
    commande_id = _identifiant(
        commande.pk if isinstance(commande, Commande) else commande, "Commande inconnue."
    )
    trouvee = Commande.objects.select_for_update().filter(pk=commande_id).first()
    if trouvee is None:
        raise RefusMetier("Commande inconnue.")
    exiger_site(utilisateur, trouvee.magasin_id)
    _poser_reglage(REGLAGE_AUTEUR, str(utilisateur.pk))
    _poser_reglage(REGLAGE_NAISSANTE, "")
    return trouvee


def refuser_si_figee(commande: Commande) -> None:
    """Une commande figée ne se modifie plus (H6) ; la base le refuse aussi (B9)."""
    if commande.figee_le is not None:
        raise CommandeFigee(
            f"La {commande} est figée : elle ne se modifie plus. "
            "Un besoin en plus passe par une nouvelle commande (H6)."
        )


def _ouvrir(utilisateur, commande: Commande | int) -> Commande:
    commande = verrouiller_commande(utilisateur, commande)
    refuser_si_figee(commande)
    return commande


def _ligne(commande: Commande, article: object) -> LigneCommande:
    article_id = _identifiant(article, "Article inconnu.")
    ligne = (
        LigneCommande.objects.select_related("article")
        .filter(commande=commande, article_id=article_id)
        .first()
    )
    if ligne is None:
        raise RefusMetier("Cet article n'est pas dans la commande.")
    return ligne


def ajouter_ligne(
    utilisateur, commande: Commande | int, *, article: object, quantite: object
) -> LigneCommande:
    """Ajoute un article à une commande non figée ; un article déjà présent est refusé :
    on change la quantité de sa ligne (H36)."""
    exiger_droit(utilisateur, DROIT, GESTE)
    article_id = _identifiant(article, "Article inconnu.")
    quantite = lire_quantite(quantite)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        article_obj = _verrouiller(Article, {article_id}).get(article_id)
        if article_obj is None:
            raise RefusMetier("Article inconnu.")
        controler_utilisable(article_obj.archive, str(article_obj))
        if LigneCommande.objects.filter(commande=commande, article=article_obj).exists():
            raise RefusMetier(
                f"« {article_obj} » est déjà dans la commande : "
                "changez la quantité de sa ligne (H36).",
                article_id=article_obj.pk,
            )
        return LigneCommande.objects.create(
            commande=commande, article=article_obj, quantite=quantite
        )


def changer_quantite(
    utilisateur, commande: Commande | int, *, article: object, quantite: object
) -> LigneCommande:
    """Change la quantité d'une ligne ; la même quantité n'écrit rien."""
    exiger_droit(utilisateur, DROIT, GESTE)
    _identifiant(article, "Article inconnu.")
    quantite = lire_quantite(quantite)
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article)
        if ligne.quantite != quantite:
            ligne.quantite = quantite
            ligne.save(update_fields=["quantite"])
        return ligne


def retirer_ligne(utilisateur, commande: Commande | int, *, article: object) -> None:
    """Retire une ligne d'une commande non figée ; jamais la dernière (H51)."""
    exiger_droit(utilisateur, DROIT, GESTE)
    _identifiant(article, "Article inconnu.")
    with transaction.atomic():
        commande = _ouvrir(utilisateur, commande)
        ligne = _ligne(commande, article)
        controler_retrait_de_ligne(LigneCommande.objects.filter(commande=commande).count())
        ligne.delete()


def changer_reference(utilisateur, commande: Commande | int, reference: object) -> Commande:
    """Pose, change ou efface (vide → aucune) la référence de la commande (ADR 0019).

    Tant que la commande n'est pas figée : comme le reste, avec le droit de saisir une
    commande. Figée : le superutilisateur actif seul (ADR 0020). La même valeur n'écrit
    rien ; tout changement va au journal d'audit, avant et après, au nom de l'utilisateur.

    Erreurs : `RefusMetier` (droit absent ou commande figée sans superutilisateur :
    `details["droit"]` ; référence refusée ; commande inconnue), `SiteNonAutorise`.
    """
    texte = lire_reference(reference)
    exiger_droit(utilisateur, DROIT, GESTE)
    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, commande)
        if commande.figee_le is not None and not (
            utilisateur.is_superuser and utilisateur.is_active
        ):
            raise RefusMetier(
                f"La {commande} est figée : seul un superutilisateur change sa référence "
                "(ADR 0019, 0020).",
                droit="superutilisateur",
            )
        if commande.reference != texte:
            commande.reference = texte
            commande.save(update_fields=["reference"])
        return commande


def _somme_par_ligne(modele, lien: str = "ligne_commande", **filtre) -> Coalesce:
    """Somme des quantités de `modele` (lignes de livraison, d'annulation, de retour) liées
    par `lien` à la ligne extérieure (`OuterRef("pk")`), restreintes par `filtre`, par
    sous-requête corrélée (zéro si rien).

    Une sous-requête par cumul, jamais deux `Sum` sur deux relations inverses dans le
    même `annotate` : la jointure multiplierait les lignes et gonflerait les sommes."""
    somme = (
        modele.objects.filter(**{lien: OuterRef("pk")}, **filtre)
        .values(lien)
        .annotate(total=Sum("quantite"))
        .values("total")
    )
    return Coalesce(
        Subquery(somme, output_field=DecimalField(**QUANTITE)),
        Value(Decimal("0")),
        output_field=DecimalField(**QUANTITE),
    )


def _livre_par_ligne() -> Coalesce:
    """Livré d'une ligne de commande (M-7)."""
    return _somme_par_ligne(LigneLivraison)


def _annule_par_ligne() -> Coalesce:
    """Annulé d'une ligne de commande (M-8)."""
    return _somme_par_ligne(LigneAnnulation)


def _repris_par_ligne() -> Coalesce:
    """Repris pour erreur d'une ligne de commande (M-9, B12, H42) : lignes de retour de
    cause `erreur_saisie` de ses lignes de livraison ; un retour `client` n'y entre pas."""
    return _somme_par_ligne(
        LigneRetour, "ligne_livraison__ligne_commande", retour__cause="erreur_saisie"
    )


def _par_ligne(commande: Commande | int, somme: Coalesce) -> dict[int, Decimal]:
    commande_id = commande.pk if isinstance(commande, Commande) else commande
    lignes = LigneCommande.objects.filter(commande_id=commande_id).annotate(total=somme)
    return {ligne.pk: ligne.total for ligne in lignes}


def sommes_livrees(commande: Commande | int) -> dict[int, Decimal]:
    """Livré de chaque ligne de la commande, par id de ligne de commande (zéro si rien).

    Juste sous le verrou de la commande (`verrouiller_commande`, ADR 0008) : aucune
    livraison de cette commande ne s'enregistre alors en même temps. Sert à M-8 et M-9.
    """
    return _par_ligne(commande, _livre_par_ligne())


def sommes_annulees(commande: Commande | int) -> dict[int, Decimal]:
    """Annulé de chaque ligne de la commande, par id de ligne de commande (zéro si rien) ;
    juste sous le verrou de la commande, comme `sommes_livrees`."""
    return _par_ligne(commande, _annule_par_ligne())


def sommes_reprises(commande: Commande | int) -> dict[int, Decimal]:
    """Repris pour erreur de chaque ligne de la commande (retours de cause
    `erreur_saisie`), par id de ligne de commande (zéro si rien) ; juste sous le verrou de
    la commande, comme `sommes_livrees`."""
    return _par_ligne(commande, _repris_par_ligne())


def restes_a_livrer(commande: Commande | int) -> dict[int, Decimal]:
    """Reste à livrer de chaque ligne, par id d'article (B12), en une seule requête.

    Livré (M-7), annulé (M-8) et repris pour erreur (M-9) : une sous-requête corrélée
    chacun, à lire sous le verrou de la commande pour décider d'un geste. Sans geste, le
    reste vaut la quantité commandée.
    """
    commande_id = commande.pk if isinstance(commande, Commande) else commande
    lignes = LigneCommande.objects.filter(commande_id=commande_id).annotate(
        livre=_livre_par_ligne(), annule=_annule_par_ligne(), repris=_repris_par_ligne()
    )
    return {
        ligne.article_id: reste_a_livrer(
            commande=ligne.quantite,
            livre=ligne.livre,
            repris_pour_erreur=ligne.repris,
            annule=ligne.annule,
        )
        for ligne in lignes
    }


def lignes_dans_le_reste(
    commande: Commande, lues: list, controler: Callable[[Decimal, Decimal], None]
) -> list[tuple[LigneCommande, Decimal]]:
    """Pour un geste sur une commande verrouillée (livrer, annuler) : chaque
    ligne demandée (`stock.services.Ligne`, lue par `lire_lignes`) devient (ligne de
    commande, quantité) ; tous les refus réunis à la forme de T74 (article hors de la
    commande, quantité refusée par `controler(reste, quantité)`, reste lu sous le verrou
    par `restes_a_livrer`)."""
    return lignes_par_site_dans_le_reste(
        commande, [GroupeDeLignes(commande.magasin_id, 1, lues)], controler
    )[commande.magasin_id]


@dataclass(frozen=True)
class GroupeDeLignes:
    """Les lignes d'un geste qui touchent un même site ; `rang_depart` : rang de sa
    première ligne dans la saisie du geste (T74)."""

    site_id: int
    rang_depart: int
    lues: list


def lignes_par_site_dans_le_reste(
    commande: Commande, groupes: list[GroupeDeLignes], controler: Callable[[Decimal, Decimal], None]
) -> dict[int, list[tuple[LigneCommande, Decimal]]]:
    """Comme `lignes_dans_le_reste`, pour un geste qui touche plusieurs sites (M-15, ADR
    0015) : un article servi par deux sites est contrôlé sur la somme de ses quantités,
    contre le reste lu une seule fois sous le verrou. Rend {site : [(ligne, quantité)]} ;
    tous les refus réunis, avec leur rang dans le geste et le site de leur ligne."""
    par_article = {ligne.article_id: ligne for ligne in commande.lignes.all()}
    articles = Article.objects.in_bulk(
        {demandee.article for groupe in groupes for demandee in groupe.lues}
    )
    restes = restes_a_livrer(commande)
    pris: dict[int, Decimal] = {}
    refus: list[dict] = []
    retenues: dict[int, list[tuple[LigneCommande, Decimal]]] = {}
    for groupe in groupes:
        retenues[groupe.site_id] = []
        for rang, demandee in enumerate(groupe.lues, start=groupe.rang_depart):
            article = articles[demandee.article]  # existe : lu par `lire_lignes`
            ligne = par_article.get(demandee.article)
            try:
                if ligne is None:
                    raise RefusMetier("cet article n'est pas dans la commande.")
                deja = pris.get(demandee.article, Decimal(0))
                controler(restes[demandee.article] - deja, demandee.quantite)
            except RefusMetier as erreur:
                message = RefusMetier(f"{article} : {erreur.message}")
                refus.append(_refus_de_ligne(rang, article, groupe.site_id, message))
            else:
                pris[demandee.article] = deja + demandee.quantite
                retenues[groupe.site_id].append((ligne, demandee.quantite))
    _lever(refus)
    return retenues


def figer_et_solder(commande: Commande, *, maintenant: datetime | None = None) -> None:
    """Après un geste sur une commande verrouillée (`verrouiller_commande`) : un seul UPDATE.

    - `figee_le` posée si elle est nulle (première livraison ou annulation, ADR 0008),
      à l'heure du serveur (T101) ;
    - `soldee_le` posée si tout reste est nul (`restes_a_livrer`, geste qu'on vient
      d'écrire compris), à la date réelle la plus tardive des livraisons et des
      annulations de la commande (T101, T107 : avec l'antidatage, le dernier saisi
      n'est pas forcément le plus tardif ; les retours n'y entrent pas, T117) ;
    - `soldee_le` remise à nulle si un reste redevient positif : une reprise pour erreur
      rouvre la commande (B12, H42, T33 ; permis par le déclencheur « commande figée »).
    """
    champs = []
    if commande.figee_le is None:
        commande.figee_le = maintenant or timezone.now()
        champs.append("figee_le")
    restes = restes_a_livrer(commande)
    if commande.soldee_le is not None and any(restes.values()):
        commande.soldee_le = None
        champs.append("soldee_le")
    elif commande.soldee_le is None and not any(restes.values()):
        dates = [
            modele.objects.filter(commande=commande).aggregate(date=Max("operation__date_reelle"))[
                "date"
            ]
            for modele in (Livraison, Annulation)
        ]
        dates = [date for date in dates if date is not None]
        if dates:
            derniere = max(dates)
            commande.soldee_le = derniere
            champs.append("soldee_le")
    if champs:
        commande.save(update_fields=champs)


def sommes_retournees(livraison: Livraison | int) -> dict[int, Decimal]:
    """Retourné de chaque ligne de la livraison, causes `client` et `erreur_saisie`
    confondues, par id de ligne de livraison (zéro si rien) ; juste sous le verrou de la
    commande de la livraison (ADR 0008, B10), comme `sommes_livrees`."""
    livraison_id = livraison.pk if isinstance(livraison, Livraison) else livraison
    lignes = LigneLivraison.objects.filter(livraison_id=livraison_id).annotate(
        total=_somme_par_ligne(LigneRetour, "ligne_livraison")
    )
    return {ligne.pk: ligne.total for ligne in lignes}


def lignes_dans_la_livraison(
    livraison: Livraison, lues: list
) -> list[tuple[LigneLivraison, Decimal]]:
    """Pour un retour, commande de la livraison verrouillée (M-9, T120) : chaque ligne
    demandée (`stock.services.Ligne`, lue par `lire_lignes` ; l'article désigne la ligne
    de livraison, unique par commande, H36) devient (ligne de livraison, quantité) ; tous
    les refus réunis à la forme de T74 : article hors de la livraison, article archivé (il
    ne reçoit plus de mouvement, T56 ; refus lisible avant le service), quantité au-delà
    du livré moins le déjà retourné, causes confondues (`controler_retour`, H13), lu sous
    le verrou par `sommes_retournees`."""
    par_article = {
        ligne.ligne_commande.article_id: ligne
        for ligne in livraison.lignes.select_related("ligne_commande")
    }
    articles = Article.objects.in_bulk({demandee.article for demandee in lues})
    retournes = sommes_retournees(livraison)
    site_id = livraison.operation.site_id
    refus: list[dict] = []
    retenues = []
    for rang, demandee in enumerate(lues, start=1):
        article = articles[demandee.article]  # existe : lu par `lire_lignes`
        ligne = par_article.get(demandee.article)
        try:
            if ligne is None:
                raise RefusMetier("cet article n'est pas dans la livraison.")
            controler_utilisable(article.archive, str(article))
            controler_retour(ligne.quantite, retournes[ligne.pk], demandee.quantite)
        except RefusMetier as erreur:
            message = RefusMetier(f"{article} : {erreur.message}")
            refus.append(_refus_de_ligne(rang, article, site_id, message))
        else:
            retenues.append((ligne, demandee.quantite))
    _lever(refus)
    return retenues
