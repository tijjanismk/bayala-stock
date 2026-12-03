"""Rapports des mouvements (A-5) : journal des mouvements, corrections, ruptures.

Chaque requête rend un `QuerySet` de dictionnaires typés, la même pour l'écran et
pour le fichier (`rapports/export.py`). Rien ici n'écrit.

Périmètre (ADR 0009, T206) : les lignes portent l'auteur et le motif, donc
`sites_en_lecture` seulement ; `comptes.voir_stock_tous_sites` n'y ajoute rien
(H46). Un mouvement se lit par son site ; ceux d'un transfert se lisent aussi
par l'autre côté (envoi et réception, origine et destination). Le filtre `site`
garde les mouvements posés sur ce site ; un site demandé hors de la lecture (ou
inconnu, ou mal formé) lève `SiteNonAutorise` (403, T49 ; `commun.sites_lus`).
Période : `depuis` et `jusqua` compris, en jours du calendrier à Bamako (T23).

Journal enrichi (A-26, A-27 ; porteur, 2026-12-02 : « peaufiner journal de mouvement ») :
- document d'origine : la commande et son client pour une livraison ou un retour, seulement
  si l'utilisateur lit le magasin de la commande (comme `GET /commandes`), sinon vides (T892) ;
  le déplacement (numéro, origine, destination) d'un envoi ou d'une réception ; l'original
  qu'une contre-passation défait ; un document remplacé ou contre-passé (ADR 0020) dit son
  état et son remplaçant ; un document corrigé, l'original qu'il remplace (A-18) ;
- « saisi après coup » : jour de saisie après le jour du geste, à Bamako (`metier.dates`) ;
- entrée et sortie : la quantité coupée en deux, la sortie gardant son signe, si bien que
  entrée + sortie = quantité ; vides pour une ligne en transit, qui ne change pas le stock du
  site (T891) ; « stock après » quand le filtre porte un site et un article (comme la fiche
  article, M-11) ; totaux des entrées et sorties quand le filtre porte un article (T893).
"""

from datetime import date
from decimal import Decimal

from django.db.models import (
    BooleanField,
    Case,
    CharField,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, TruncDate
from django.db.models.lookups import GreaterThan

from commandes.models import Annulation, Commande, LigneAnnulation, Livraison, Retour
from comptes.models import Utilisateur
from comptes.perimetre import sites_en_lecture
from metier.dates import FUSEAU
from metier.numeros import cle_de_commande, numero_commande, numero_deplacement
from stock.models import Mouvement, Nature, Operation, Reception, Transfert

from .commun import (
    debut,
    fin,
    numero_d_operation,
    sites_du_magasin,
    sites_lus,
    vivants,
)
from .export import Colonne
from .tri import Groupe, Ordre, Sens, ordonner, ordre_de, par_code_et_nom, par_jour, sous_totaux

QUANTITE = DecimalField(max_digits=12, decimal_places=3)
ZERO = Decimal("0.000")

# Libellé français de la nature (« entrée »), calculé par la base : l'écran et le
# fichier lisent les mêmes lignes, sans retouche en Python.
NATURE_LIBELLE = Case(
    *[When(operation__nature=code, then=Value(libelle)) for code, libelle in Nature.choices],
    default=F("operation__nature"),
    output_field=CharField(),
)

# Entrée et sortie (A-27, T891) : une ligne en transit ne change pas le stock du site.
ENTREE = Case(
    When(en_transit=True, then=Value(None)),
    When(quantite__gt=0, then=F("quantite")),
    default=Value(ZERO),
    output_field=QUANTITE,
)
SORTIE = Case(
    When(en_transit=True, then=Value(None)),
    When(quantite__lt=0, then=F("quantite")),
    default=Value(ZERO),
    output_field=QUANTITE,
)

# Saisi après coup (A-26) : le jour de saisie suit le jour du geste, à Bamako (T23).
SAISI_APRES_COUP = ExpressionWrapper(
    GreaterThan(
        TruncDate("operation__date_saisie", tzinfo=FUSEAU),
        TruncDate("date_reelle", tzinfo=FUSEAU),
    ),
    output_field=BooleanField(),
)

# Document remplacé ou contre-passé (ADR 0020) : en mots, comme l'écran le dit (ADR 0021).
REMPLACE, CONTRE_PASSE = "remplacé", "contre-passé"
DOCUMENT_ETAT = Case(
    When(operation__remplacee_par__isnull=False, then=Value(REMPLACE)),
    When(operation__contre_passee_par__isnull=False, then=Value(CONTRE_PASSE)),
    default=Value(None),
    output_field=CharField(),
)

# La commande d'une livraison, ou de la livraison d'un retour.
_COMMANDES = ("operation__livraison__commande", "operation__retour__livraison__commande")

# Champs du document d'origine que `completer_documents` remplit après la lecture (T896).
CHAMPS_DU_DOCUMENT = (
    "commande_id",
    "commande_numero",
    "client_id",
    "client_nom",
    "deplacement_id",
    "deplacement_numero",
    "origine_code",
    "origine_nom",
    "destination_code",
    "destination_nom",
)


def completer_documents(utilisateur):
    """La fonction qui ajoute à des lignes du journal leur document d'origine (A-26) : la
    commande et son client pour une livraison ou un retour, si l'utilisateur lit le magasin de
    la commande (sinon vides, T892) ; le déplacement d'un envoi ou d'une réception, son origine
    et sa destination (sans numéro pour un envoi d'avant l'ADR 0024).

    Lu par paquet de lignes, en trois requêtes sur les clés des opérations, et non par
    jointures dans la requête du journal : vingt jointures de plus en faisaient décupler le
    temps de planification (T896). L'écran et le fichier passent par cette même fonction."""
    magasins_lus = set(sites_en_lecture(utilisateur).values_list("pk", flat=True))

    def completer(lignes: list[dict]) -> list[dict]:
        par_nature: dict[str, set[int]] = {}
        for ligne in lignes:
            ligne.update(dict.fromkeys(CHAMPS_DU_DOCUMENT))
            par_nature.setdefault(ligne["nature"], set()).add(ligne["operation_id"])
        commandes = _commandes_de(par_nature, magasins_lus)
        deplacements = _deplacements_de(par_nature)
        for ligne in lignes:
            ligne.update(commandes.get(ligne["operation_id"], {}))
            ligne.update(deplacements.get(ligne["operation_id"], {}))
        return lignes

    return completer


def _commandes_de(par_nature: dict, magasins_lus: set[int]) -> dict[int, dict]:
    champs = {"cle_commande": "commande_id", "magasin": "commande__magasin_id"}
    champs |= {"cle_client": "commande__client_id", "nom_client": "commande__client__nom"}
    lues = [
        *Livraison.objects.filter(operation_id__in=par_nature.get(Nature.LIVRAISON, ())).values(
            "operation_id", **{cle: F(champ) for cle, champ in champs.items()}
        ),
        *Retour.objects.filter(operation_id__in=par_nature.get(Nature.RETOUR, ())).values(
            "operation_id", **{cle: F(f"livraison__{champ}") for cle, champ in champs.items()}
        ),
    ]
    return {
        lue["operation_id"]: {
            "commande_id": lue["cle_commande"],
            "commande_numero": numero_commande(lue["cle_commande"]),
            "client_id": lue["cle_client"],
            "client_nom": lue["nom_client"],
        }
        for lue in lues
        if lue["magasin"] in magasins_lus
    }


def _deplacements_de(par_nature: dict) -> dict[int, dict]:
    champs = {
        "deplacement_id": "deplacement__id",
        "origine_code": "operation__site__code",
        "origine_nom": "operation__site__nom",
        "destination_code": "site_destination__code",
        "destination_nom": "site_destination__nom",
    }
    lus = [
        *Transfert.objects.filter(operation_id__in=par_nature.get(Nature.ENVOI, ())).values(
            "operation_id", **{cle: F(champ) for cle, champ in champs.items()}
        ),
        *Reception.objects.filter(operation_id__in=par_nature.get(Nature.RECEPTION, ())).values(
            "operation_id", **{cle: F(f"transfert__{champ}") for cle, champ in champs.items()}
        ),
    ]
    return {
        lu["operation_id"]: {
            **{cle: lu[cle] for cle in champs},
            "deplacement_numero": (
                numero_deplacement(lu["deplacement_id"]) if lu["deplacement_id"] else None
            ),
        }
        for lu in lus
    }


def _mouvements_lisibles(utilisateur, site):
    sites = sites_lus(utilisateur, site)
    if site is not None:
        return Mouvement.objects.filter(site_id__in=sites)
    # L'autre côté d'un transfert (ADR 0009) : l'origine lit la ligne en transit de son
    # envoi (posée sur la destination) et la réception ; la destination lit l'envoi
    # (et la destination d'un retour à l'expéditeur, H33).
    transferts = Operation.objects.filter(
        Q(nature=Nature.ENVOI, transfert__site_destination__in=sites)
        | Q(nature=Nature.RECEPTION, reception__transfert__operation__site__in=sites)
        | Q(nature=Nature.RECEPTION, reception__transfert__site_destination__in=sites)
    ).values("pk")
    return Mouvement.objects.filter(
        Q(site_id__in=sites) | Q(operation__site_id__in=sites) | Q(operation__in=transferts)
    )


def _filtre_de_commande(utilisateur, numero: str) -> Q:
    """Les mouvements de la commande `numero` (« CMD-42 » ou « 42 », sinon 422) ; aucun si
    l'utilisateur ne lit pas son magasin : le filtre ne dit pas qu'elle existe (T892)."""
    cle = cle_de_commande(numero)
    if not Commande.objects.filter(pk=cle, magasin__in=sites_en_lecture(utilisateur)).exists():
        return Q(pk__in=[])
    return Q(**{f"{_COMMANDES[0]}_id": cle}) | Q(**{f"{_COMMANDES[1]}_id": cle})


def mouvements_filtres(
    utilisateur,
    *,
    site: int | None = None,
    magasin: int | None = None,
    article: int | None = None,
    nature: str | None = None,
    auteur: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    commande: str | None = None,
    reference: str | None = None,
    apres_coup: bool | None = None,
    sans_remplaces: bool = False,
) -> QuerySet:
    """Les mouvements lisibles, filtrés : la base du journal et de ses sous-totaux.
    `sans_remplaces` : les seuls documents vivants (`commun.vivants`), pour le rapport des
    corrections (A-21, T942) ; le journal montre tout, originaux et contre-passations."""
    mouvements = _mouvements_lisibles(utilisateur, site)
    if sans_remplaces:
        mouvements = vivants(mouvements)
    if magasin is not None:
        mouvements = mouvements.filter(site_id__in=sites_du_magasin(utilisateur, magasin))
    if article is not None:
        mouvements = mouvements.filter(article_id=article)
    if nature is not None:
        mouvements = mouvements.filter(operation__nature=nature)
    if auteur is not None:
        mouvements = mouvements.filter(operation__auteur_id=auteur)
    if depuis is not None:
        mouvements = mouvements.filter(date_reelle__gte=debut(depuis))
    if jusqua is not None:
        mouvements = mouvements.filter(date_reelle__lt=fin(jusqua))
    if commande is not None:
        mouvements = mouvements.filter(_filtre_de_commande(utilisateur, commande))
    if reference:
        mouvements = mouvements.filter(operation__reference__icontains=reference.strip())
    if apres_coup is not None:
        mouvements = mouvements.alias(apres_coup=SAISI_APRES_COUP).filter(apres_coup=apres_coup)
    return mouvements


def _stock_apres():
    """Le stock du site, hors transit, après chaque mouvement (ADR 0004 : jamais enregistré) :
    la somme de tout l'historique du site et de l'article jusqu'à lui, à date égale par l'id,
    comme la fiche article (M-11, T85)."""
    jusqu_a_lui = Mouvement.objects.filter(
        Q(date_reelle__lt=OuterRef("date_reelle"))
        | Q(date_reelle=OuterRef("date_reelle"), pk__lte=OuterRef("pk")),
        site_id=OuterRef("site_id"),
        article_id=OuterRef("article_id"),
        en_transit=False,
    )
    somme = jusqu_a_lui.order_by().values("site_id").annotate(somme=Sum("quantite"))
    return Coalesce(Subquery(somme.values("somme")[:1]), Value(ZERO), output_field=QUANTITE)


def journal_des_mouvements(
    utilisateur,
    *,
    ordre: Ordre | None = None,
    tri: str | None = None,
    sens: Sens | None = None,
    groupe: str | None = None,
    **filtres,
) -> QuerySet:
    """Chaque mouvement lisible, avec son opération : du plus récent au plus ancien, sauf
    `tri` ou `sens` (A-20, `rapports/tri.py`). Le document d'origine s'y ajoute après la
    lecture, par `completer_documents` (A-26, T896)."""
    avec_stock_apres = filtres.get("site") is not None and filtres.get("article") is not None
    lignes = mouvements_filtres(utilisateur, **filtres).values(
        "date_reelle",
        "quantite",
        "en_transit",
        "site_id",
        "article_id",
        "operation_id",
        mouvement_id=F("id"),
        site_code=F("site__code"),
        site_nom=F("site__nom"),
        article_code=F("article__code"),
        article_nom=F("article__nom"),
        entree=ENTREE,
        sortie=SORTIE,
        stock_apres=_stock_apres() if avec_stock_apres else Value(None, QUANTITE),
        nature=F("operation__nature"),
        nature_libelle=NATURE_LIBELLE,
        numero=numero_d_operation("operation__nature", "operation_id"),
        annule_operation_id=F("operation__annule_id"),
        annule_numero=numero_d_operation("operation__annule__nature", "operation__annule_id"),
        document_etat=DOCUMENT_ETAT,
        remplacant_operation_id=F("operation__remplacee_par__id"),
        remplacant_numero=numero_d_operation(
            "operation__remplacee_par__nature", "operation__remplacee_par__id"
        ),
        # A-18 : le document corrigé dit l'original qu'il remplace (ADR 0020).
        remplace_operation_id=F("operation__remplace_id"),
        remplace_numero=numero_d_operation("operation__remplace__nature", "operation__remplace_id"),
        auteur=F("operation__auteur__username"),
        date_saisie=F("operation__date_saisie"),
        saisi_apres_coup=SAISI_APRES_COUP,
        motif=F("operation__motif"),
        reference=F("operation__reference"),
    )
    return ordonner(lignes, ordre or ORDRE_JOURNAL, tri, sens, groupe)


SOMMES_DU_JOURNAL = {"quantite": Sum("quantite"), "entree": Sum(ENTREE), "sortie": Sum(SORTIE)}
SOMMES_DES_CORRECTIONS = {"quantite": Sum("quantite")}  # inchangées par A-27


def sous_totaux_du_journal(
    utilisateur, *, groupe: str, ordre: Ordre | None = None, enrichi: bool = True, **filtres
) -> list[dict]:
    """Une ligne par groupe sur tout le jeu filtré ; les quantités seulement quand un groupe n'a
    qu'un article (T702). Journal enrichi (A-27) : entrées et sorties en plus de la quantité
    nette, et filtré sur un article, tout groupe s'additionne (T893). Les corrections gardent
    leurs sous-totaux d'avant (`enrichi=False`)."""
    return sous_totaux(
        mouvements_filtres(utilisateur, **filtres),
        ordre or ORDRE_JOURNAL,
        groupe,
        sommes=SOMMES_DU_JOURNAL if enrichi else SOMMES_DES_CORRECTIONS,
        additionne=enrichi and filtres.get("article") is not None,
    )


def totaux_du_journal(utilisateur, **filtres) -> dict | None:
    """Entrées et sorties de tout le jeu filtré (A-27), seulement pour un article : des
    unités différentes ne s'additionnent pas (T214, T893)."""
    if filtres.get("article") is None:
        return None
    sommes = mouvements_filtres(utilisateur, **filtres).aggregate(
        entrees=Sum(ENTREE, default=Value(ZERO, QUANTITE)),
        sorties=Sum(SORTIE, default=Value(ZERO, QUANTITE)),
    )
    return {cle: str(valeur) for cle, valeur in sommes.items()}


def auteurs_lisibles(utilisateur) -> QuerySet:
    """Les auteurs des mouvements que l'utilisateur lit (A-27), leur identifiant seul, par
    ordre alphabétique : de quoi remplir le filtre par auteur, rien de plus (T894)."""
    auteurs = _mouvements_lisibles(utilisateur, None).values("operation__auteur_id")
    return (
        Utilisateur.objects.filter(pk__in=auteurs)
        .order_by("username", "pk")
        .values("id", identifiant=F("username"))
    )


def ruptures(
    utilisateur,
    *,
    site: int | None = None,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    tri: str | None = None,
    sens: Sens | None = None,
) -> QuerySet:
    """Quantités annulées pour rupture (H43, B11), par magasin et par article ; les
    annulations de cause `client` ou `erreur` n'y entrent pas, ni une annulation remplacée
    (ADR 0020, T626) : son corrigé compte à sa place, avec sa propre cause."""
    lignes = LigneAnnulation.objects.filter(
        annulation__cause=Annulation.Cause.RUPTURE,
        annulation__operation__remplacee_par__isnull=True,
        annulation__operation__site_id__in=sites_lus(utilisateur, site),
    )
    if article is not None:
        lignes = lignes.filter(ligne_commande__article_id=article)
    if depuis is not None:
        lignes = lignes.filter(annulation__operation__date_reelle__gte=debut(depuis))
    if jusqua is not None:
        lignes = lignes.filter(annulation__operation__date_reelle__lt=fin(jusqua))
    regroupees = lignes.values(
        site_id=F("annulation__operation__site_id"),
        site_code=F("annulation__operation__site__code"),
        site_nom=F("annulation__operation__site__nom"),
        article_id=F("ligne_commande__article_id"),
        article_code=F("ligne_commande__article__code"),
        article_nom=F("ligne_commande__article__nom"),
    ).annotate(quantite=Sum("quantite"), annulations=Count("annulation", distinct=True))
    return ordonner(regroupees, ORDRE_RUPTURES, tri, sens)


COLONNES_JOURNAL = [
    Colonne("date_reelle", "Date réelle", "date_heure"),
    Colonne("site_code", "Site", "texte", 10),
    Colonne("site_nom", "Nom du site"),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("quantite", "Quantité", "quantite"),
    Colonne("entree", "Entrée", "quantite"),
    Colonne("sortie", "Sortie", "quantite"),
    Colonne("stock_apres", "Stock après", "quantite"),
    Colonne("en_transit", "En transit", "oui_non", 10),
    Colonne("nature_libelle", "Nature", "texte", 22),
    Colonne("numero", "Numéro", "texte", 12),
    Colonne("commande_numero", "Commande", "texte", 12),
    Colonne("client_nom", "Client", "texte", 24),
    Colonne("deplacement_numero", "Déplacement", "texte", 12),
    Colonne("origine_code", "Origine", "texte", 10),
    Colonne("destination_code", "Destination", "texte", 12),
    Colonne("annule_numero", "Annule", "texte", 12),
    Colonne("document_etat", "État du document", "texte", 16),
    Colonne("remplacant_numero", "Remplacé par", "texte", 14),
    Colonne("remplace_numero", "Remplace", "texte", 12),  # A-18
    Colonne("auteur", "Auteur", "texte", 16),
    Colonne("date_saisie", "Date de saisie", "date_heure"),
    Colonne("saisi_apres_coup", "Saisi après coup", "oui_non", 10),
    Colonne("motif", "Motif", "texte", 40),
    Colonne("reference", "Référence", "texte", 20),
]

# Le rapport des corrections garde ses colonnes d'avant A-26 (porteur, 2026-12-02).
COLONNES_CORRECTIONS = [
    c
    for c in COLONNES_JOURNAL
    if c.cle
    in (
        "date_reelle",
        "site_code",
        "site_nom",
        "article_code",
        "article_nom",
        "quantite",
        "numero",
        "auteur",
        "date_saisie",
        "motif",
        "reference",
    )
]

COLONNES_RUPTURES = [
    Colonne("site_code", "Magasin", "texte", 10),
    Colonne("site_nom", "Nom du magasin"),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("quantite", "Quantité annulée", "quantite", 16),
    Colonne("annulations", "Annulations", "entier", 12),
]

# Tri et regroupements (A-20) : les colonnes permises sont celles du fichier.

_GROUPES_COMMUNS = {
    "jour": par_jour("date_reelle"),
    "site": par_code_et_nom("site__code", "site__nom"),
    "article": par_code_et_nom("article__code", "article__nom", additionne=True),
}
_NUMERO = {"numero": ("operation__nature", "operation_id")}
# Un numéro se trie par sa clé, pas comme un texte (« CMD-10 » après « CMD-9 »).
_NUMEROS_DU_JOURNAL = {
    **_NUMERO,
    "annule_numero": ("annule_operation_id",),
    "remplacant_numero": ("remplacant_operation_id",),
    "remplace_numero": ("remplace_operation_id",),
}

ORDRE_JOURNAL = ordre_de(
    COLONNES_JOURNAL,
    defaut="date_reelle",
    sens="desc",
    depart=("date_reelle", "id"),
    champs=_NUMEROS_DU_JOURNAL,
    # Le stock après se lit ligne à ligne : trier par lui reviendrait à trier par date. Le
    # document d'origine est complété après la lecture (T896) : il ne se trie pas.
    exclues=("stock_apres", *CHAMPS_DU_DOCUMENT),
    groupes={
        **_GROUPES_COMMUNS,
        "nature": Groupe(F("operation__nature"), NATURE_LIBELLE),
    },
    vides=(
        "entree",
        "sortie",
        "annule_numero",
        "document_etat",
        "remplacant_numero",
        "remplace_numero",
    ),
)
ORDRE_CORRECTIONS = ordre_de(
    COLONNES_CORRECTIONS,
    defaut="date_reelle",
    sens="desc",
    depart=("date_reelle", "id"),
    champs=_NUMERO,
    groupes=_GROUPES_COMMUNS,
)
ORDRE_RUPTURES = ordre_de(
    COLONNES_RUPTURES, defaut="site_code", sens="asc", depart=("site_code", "article_code")
)
