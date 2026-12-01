"""Requêtes de stock et fiche article (ADR 0004, 0009 ; M-11).

Le stock se calcule à partir des mouvements ; rien ici n'écrit. « Stock au jour
J » = mouvements dont la date réelle précède le début du jour J + 1 à Bamako
(T23) ; à date réelle égale, l'id départage.

Périmètre (ADR 0009, H46, T48) :
- quantités (`stock_present`, `stock_a_date`, `stock_total`, `transit`) : sites de
  `sites_en_lecture` (archivés compris, B4), ou tous les sites avec le droit
  `comptes.voir_stock_tous_sites` ; elles ne portent ni auteur ni motif ;
- fiche article (auteur, motif, opération) : sites de `sites_en_lecture`
  seulement ; ce droit ne la donne pas. Un site hors lecture lève
  `SiteNonAutorise` (même texte, T49).
Un site demandé explicitement et non lisible (inconnu, hors périmètre, id mal
formé) lève `SiteNonAutorise` dans toutes les requêtes ; un article mal formé ou
un jour hors du calendrier lève `RefusMetier`.
Un mouvement se lit par son propre site : la ligne en transit d'un envoi se lit
sur le site qui va recevoir (T88). Exception de l'ADR 0009 (M-10) : dans la fiche
article, l'origine d'un envoi lit aussi les mouvements de son envoi et de la
réception qui le solde, posés sur un autre site (quantité, opération, auteur,
motif) ; leur `stock_apres` est vide, car il dirait le stock de ce site.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import connection
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce

from comptes.perimetre import SiteNonAutorise, sites_en_lecture
from metier.dates import debut_du_jour_a_bamako
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site

from .models import Mouvement, Reception, Solde, Transfert

ZERO = Decimal("0.000")
DROIT_TOUS_SITES = "comptes.voir_stock_tous_sites"


@dataclass(frozen=True)
class StockSite:
    """Stock d'un article sur un site à une date : quantités seulement (H46)."""

    site_id: int
    article_id: int
    disponible: Decimal  # hors transit
    transit: Decimal
    total: Decimal  # disponible + transit (H11)


@dataclass(frozen=True)
class StockTotal:
    """Stock d'un article sur tous les sites lisibles à une date, transit compris."""

    article_id: int
    disponible: Decimal
    transit: Decimal
    total: Decimal


@dataclass(frozen=True)
class LigneFiche:
    """Un mouvement de la fiche article, avec son opération et le stock après lui."""

    mouvement_id: int
    site_id: int
    quantite: Decimal
    en_transit: bool
    date_reelle: datetime
    operation_id: int
    nature: str
    auteur: str
    date_saisie: datetime
    motif: str
    reference: str
    # Disponible du site après ce mouvement ; le transit n'y entre pas (T85). Vide (`None`)
    # pour une ligne lue par l'origine d'un envoi sur un autre site (ADR 0009, M-10).
    stock_apres: Decimal | None
    site_code: str
    site_nom: str
    # « Pour ou depuis » (A-11, T259) : le client d'une livraison ou d'un retour (nom et
    # quartier, jamais le téléphone : T215), l'autre site d'un transfert ; vides sinon.
    client_id: int | None
    client_nom: str | None
    client_quartier: str | None
    autre_site_id: int | None
    autre_site_code: str | None
    autre_site_nom: str | None


def _borne(jour: date) -> datetime:
    """Premier instant qui n'appartient plus au jour `jour` (T23)."""
    try:
        return debut_du_jour_a_bamako(jour) + timedelta(days=1)
    except OverflowError:
        raise RefusMetier("Ce jour est hors du calendrier.") from None


def _id(valeur, erreur: Exception) -> int:
    """L'id d'un objet ou d'un entier ; `erreur` pour tout le reste (« abc », None…)."""
    if isinstance(valeur, Site | Article):
        valeur = valeur.pk
    if isinstance(valeur, bool):
        raise erreur
    try:
        return int(valeur)
    except TypeError, ValueError:
        raise erreur from None


def _articles(articles: Iterable | None) -> list[int] | None:
    if articles is None:
        return None
    return [_id(article, RefusMetier("Article inconnu.")) for article in articles]


def _sites_pour_les_quantites(utilisateur, sites: Iterable | None) -> list[int] | None:
    """Sites dont l'utilisateur lit les quantités, ou `None` pour « tous » (ADR 0009, H46).

    Un site demandé qui n'est pas lisible (ou qui n'existe pas) lève `SiteNonAutorise` (T49).
    """
    actif = utilisateur.is_authenticated and utilisateur.is_active
    tous = actif and utilisateur.has_perm(DROIT_TOUS_SITES)
    lisibles = Site.objects.all() if tous else sites_en_lecture(utilisateur)
    if sites is None:
        return None if tous else list(lisibles.values_list("pk", flat=True))
    demandes = {_id(site, SiteNonAutorise()) for site in sites}
    if lisibles.filter(pk__in=demandes).count() != len(demandes):
        raise SiteNonAutorise()
    return sorted(demandes)


def _mouvements_lisibles(utilisateur, sites: Iterable | None):
    """Mouvements dont l'utilisateur lit les quantités (ADR 0009, H46)."""
    ids = _sites_pour_les_quantites(utilisateur, sites)
    mouvements = Mouvement.objects.all()
    return mouvements if ids is None else mouvements.filter(site_id__in=ids)


def _sommes():
    return {
        "disponible": Sum("quantite", filter=Q(en_transit=False), default=ZERO),
        "transit": Sum("quantite", filter=Q(en_transit=True), default=ZERO),
    }


def stock_present(
    utilisateur,
    *,
    sites: Iterable | None = None,
    articles: Iterable | None = None,
) -> list[StockSite]:
    """Stock présent de chaque (site, article) qui a un solde, lu sur `Solde` (ADR 0004 :
    il « sert directement l'écran stock par site du jour »). Hors transit, que
    `transit()` donne à part : `transit` vaut zéro ici. Triés par site puis article.
    """
    articles = _articles(articles)
    ids = _sites_pour_les_quantites(utilisateur, sites)
    soldes = Solde.objects.all() if ids is None else Solde.objects.filter(site_id__in=ids)
    if articles is not None:
        soldes = soldes.filter(article_id__in=articles)
    lignes = soldes.order_by("site_id", "article_id").values_list(
        "site_id", "article_id", "quantite"
    )
    return [
        StockSite(site_id=site_id, article_id=article_id, disponible=q, transit=ZERO, total=q)
        for site_id, article_id, q in lignes
    ]


def stock_a_date(
    utilisateur,
    jour: date,
    *,
    sites: Iterable[int] | None = None,
    articles: Iterable[int] | None = None,
) -> list[StockSite]:
    """Stock de chaque (site, article) qui a un mouvement à la fin du jour `jour`.

    Triés par site puis article ; `sites` et `articles` restreignent la lecture,
    jamais au-delà du périmètre.
    """
    borne, articles = _borne(jour), _articles(articles)
    mouvements = _mouvements_lisibles(utilisateur, sites).filter(date_reelle__lt=borne)
    if articles is not None:
        mouvements = mouvements.filter(article_id__in=articles)
    lignes = (
        mouvements.values("site_id", "article_id")
        .annotate(**_sommes())
        .order_by("site_id", "article_id")
    )
    return [
        StockSite(
            site_id=ligne["site_id"],
            article_id=ligne["article_id"],
            disponible=ligne["disponible"],
            transit=ligne["transit"],
            total=ligne["disponible"] + ligne["transit"],
        )
        for ligne in lignes
    ]


def stock_total(
    utilisateur, jour: date, *, articles: Iterable[int] | None = None
) -> list[StockTotal]:
    """Stock de chaque article, tous les sites lisibles réunis, transit compris (H11).

    Un site archivé depuis compte à une date passée (B4).
    """
    borne, articles = _borne(jour), _articles(articles)
    mouvements = _mouvements_lisibles(utilisateur, None).filter(date_reelle__lt=borne)
    if articles is not None:
        mouvements = mouvements.filter(article_id__in=articles)
    lignes = mouvements.values("article_id").annotate(**_sommes()).order_by("article_id")
    return [
        StockTotal(
            article_id=ligne["article_id"],
            disponible=ligne["disponible"],
            transit=ligne["transit"],
            total=ligne["disponible"] + ligne["transit"],
        )
        for ligne in lignes
    ]


def transit(
    utilisateur, jour: date | None = None, *, sites: Iterable[int] | None = None
) -> list[StockSite]:
    """Marchandise en transit vers chaque site, à la fin du jour `jour` (aujourd'hui
    si `None`) ; seuls les couples dont le transit n'est pas nul (index partiel)."""
    borne = _borne(jour) if jour is not None else None
    mouvements = _mouvements_lisibles(utilisateur, sites).filter(en_transit=True)
    if borne is not None:
        mouvements = mouvements.filter(date_reelle__lt=borne)
    lignes = (
        mouvements.values("site_id", "article_id")
        .annotate(transit=Sum("quantite"))
        .exclude(transit=0)
        .order_by("site_id", "article_id")
    )
    return [
        StockSite(
            site_id=ligne["site_id"],
            article_id=ligne["article_id"],
            disponible=ZERO,
            transit=ligne["transit"],
            total=ligne["transit"],
        )
        for ligne in lignes
    ]


def envois_en_transit(
    utilisateur, jour: date | None = None, *, sites: Iterable[int] | None = None
) -> int:
    """Nombre d'envois encore en transit vers les sites lus, à la fin du jour `jour`
    (aujourd'hui si `None`) : ceux dont les mouvements en transit ne s'annulent pas
    encore (A-11, T258). Même périmètre que `transit()` : une quantité, sans auteur."""
    mouvements = _mouvements_lisibles(utilisateur, sites).filter(en_transit=True)
    if jour is not None:
        mouvements = mouvements.filter(date_reelle__lt=_borne(jour))
    # L'envoi porte l'id du transfert ; la réception le retrouve par son transfert ; la
    # contre-passation d'un envoi ou d'une réception, par l'original qu'elle défait (M-20).
    envoi = Coalesce(
        "operation__reception__transfert_id",
        "operation__annule__reception__transfert_id",
        "operation__annule_id",
        "operation_id",
    )
    return (
        mouvements.values(transfert=envoi).annotate(reste=Sum("quantite")).exclude(reste=0).count()
    )


# La somme glissante court sur tout l'historique du site, puis la période est
# bornée à l'extérieur : le « stock après » de la première ligne montrée est juste
# (ADR 0004 : jamais enregistré).
FICHE = """
SELECT f.id, f.site_id, f.quantite, f.en_transit, f.date_reelle, o.id, o.nature,
       u.username, o.date_saisie, o.motif, o.reference, f.stock_apres,
       s.code, s.nom, cl.id, cl.nom, cl.quartier, sa.id, sa.code, sa.nom
FROM (
    SELECT m.id, m.site_id, m.quantite, m.en_transit, m.date_reelle, m.operation_id,
           -- 0.000 et non 0 : un site dont tous les mouvements sont en transit rendait « 0 ».
           CASE WHEN m.site_id = ANY(%(sites)s) THEN
               SUM(CASE WHEN m.en_transit THEN 0.000 ELSE m.quantite END)
                   OVER (PARTITION BY m.site_id ORDER BY m.date_reelle, m.id)
           END AS stock_apres
    FROM stock_mouvement m
    WHERE m.article_id = %(article)s
      AND (m.site_id = ANY(%(sites)s)
           -- ADR 0009 : l'origine lit son envoi et la réception qui le solde (M-10).
           OR m.operation_id IN (
               SELECT t.operation_id FROM stock_transfert t
               JOIN stock_operation o ON o.id = t.operation_id
               WHERE o.site_id = ANY(%(sites)s)
               UNION ALL
               SELECT r.operation_id FROM stock_reception r
               JOIN stock_operation o ON o.id = r.transfert_id
               WHERE o.site_id = ANY(%(sites)s)))
) f
JOIN stock_operation o ON o.id = f.operation_id
JOIN comptes_utilisateur u ON u.id = o.auteur_id
JOIN referentiels_site s ON s.id = f.site_id
-- Pour ou depuis (A-11, T259) : client d'une livraison ou d'un retour.
LEFT JOIN commandes_retour rt ON rt.operation_id = o.id
LEFT JOIN commandes_livraison l ON l.operation_id = COALESCE(rt.livraison_id, o.id)
LEFT JOIN commandes_commande c ON c.id = l.commande_id
LEFT JOIN referentiels_client cl ON cl.id = c.client_id
-- L'autre site d'un transfert : l'origine pour une ligne de la destination, sinon la
-- destination (retour à l'expéditeur compris).
LEFT JOIN stock_reception r ON r.operation_id = o.id
LEFT JOIN stock_transfert t ON t.operation_id = COALESCE(r.transfert_id, o.id)
LEFT JOIN stock_operation ot ON ot.id = t.operation_id
LEFT JOIN referentiels_site sa ON sa.id = CASE
    WHEN f.site_id = t.site_destination_id THEN ot.site_id ELSE t.site_destination_id END
WHERE {periode}
ORDER BY f.date_reelle, f.id
LIMIT %(limite)s
"""


def fiche_article(
    utilisateur,
    article: Article | int,
    site: Site | int | None = None,
    *,
    depuis: date | None = None,
    jusqua: date | None = None,
    limite: int | None = None,
) -> list[LigneFiche]:
    """Chaque mouvement de l'article, avec son opération, son auteur, ses deux dates,
    son motif, et le stock disponible du site après lui.

    `site=None` : tous les sites de `sites_en_lecture` ; la dernière ligne de chaque
    site lisible égale son solde. Les envois de ces sites et leurs réceptions se
    lisent aussi sur l'autre site, sans `stock_apres` (ADR 0009, M-10). `depuis` et
    `jusqua` bornent la période, jours compris ; `limite` borne le nombre de lignes lues
    (les plus anciennes), pour qu'un fichier trop long se refuse sans tout charger (A-11).
    """
    article_id = _id(article, RefusMetier("Article inconnu."))
    lisibles = sites_en_lecture(utilisateur)
    if site is None:
        sites = list(lisibles.values_list("pk", flat=True))
    else:
        site_id = _id(site, SiteNonAutorise())
        if not lisibles.filter(pk=site_id).exists():
            raise SiteNonAutorise()
        sites = [site_id]
    periode, parametres = ["TRUE"], {"article": article_id, "sites": sites, "limite": limite}
    if depuis is not None:
        periode.append("f.date_reelle >= %(depuis)s")
        parametres["depuis"] = debut_du_jour_a_bamako(depuis)
    if jusqua is not None:
        periode.append("f.date_reelle < %(jusqua)s")
        parametres["jusqua"] = _borne(jusqua)
    if not sites:
        return []
    requete = FICHE.format(periode=" AND ".join(periode))
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)
        return [LigneFiche(*ligne) for ligne in curseur.fetchall()]


# Transferts vus des deux côtés (ADR 0009, A-4)


@dataclass(frozen=True)
class LigneDeTransfert:
    """Un article d'un envoi : envoyé, reçu et écart ; reçu et écart vides avant la
    réception (T199)."""

    article_id: int
    code: str
    nom: str
    unite: str
    envoye: Decimal
    recu: Decimal | None
    ecart: Decimal | None  # envoyé − reçu (H37)


def transferts_lisibles(utilisateur, *, sens: str = "tous", site: int | None = None):
    """Transferts dont l'origine (`sens="envois"`), la destination (`"arrivees"`) ou l'une
    des deux (`"tous"`) est en lecture (ADR 0009, T199) ; `site` restreint à ce site, une
    liste vide s'il n'est pas lu (comme T197). `voir_stock_tous_sites` ne les donne pas,
    comme le détail d'une opération (T190)."""
    lisibles = sites_en_lecture(utilisateur)
    if site is not None:
        lisibles = lisibles.filter(pk=site)
    lisibles = lisibles.values("pk")
    envois = Q(operation__site__in=lisibles)
    arrivees = Q(site_destination__in=lisibles)
    filtres = {"envois": envois, "arrivees": arrivees, "tous": envois | arrivees}
    return Transfert.objects.filter(filtres[sens])


def reception_de(transfert: Transfert) -> Reception | None:
    return (
        Reception.objects.filter(transfert=transfert)
        .select_related("operation__site", "operation__auteur")
        .first()
    )


def lignes_du_transfert(transfert: Transfert) -> list[LigneDeTransfert]:
    """Par article de l'envoi, trié par code : l'envoyé (mouvements en transit de
    l'envoi) et, une fois reçu, le reçu (entrées hors transit de la réception, zéro
    s'il n'y en a pas, T95) et l'écart."""
    envoye = {
        m.article_id: m
        for m in Mouvement.objects.filter(
            operation_id=transfert.pk, en_transit=True
        ).select_related("article")
    }
    reception = Reception.objects.filter(transfert=transfert).first()
    recu = None
    if reception is not None:
        recu = dict(
            Mouvement.objects.filter(operation_id=reception.pk, en_transit=False).values_list(
                "article_id", "quantite"
            )
        )
    lignes = []
    for article_id, mouvement in envoye.items():
        quantite_recue = None if recu is None else recu.get(article_id, ZERO)
        lignes.append(
            LigneDeTransfert(
                article_id=article_id,
                code=mouvement.article.code,
                nom=mouvement.article.nom,
                unite=mouvement.article.unite_id,
                envoye=mouvement.quantite,
                recu=quantite_recue,
                ecart=None if quantite_recue is None else mouvement.quantite - quantite_recue,
            )
        )
    return sorted(lignes, key=lambda ligne: ligne.code)
