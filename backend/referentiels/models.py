"""Référentiels : sites, articles, clients (schéma des données, tables 1 à 3).

La base tient les règles que l'admin pourrait contourner (T36, T45, T46) :
code immuable, nature d'un site immuable, parent d'un dépôt de nature
magasin, ni suppression ni changement d'identifiant. Les valeurs par défaut
sont aussi tenues par la base (`db_default`, T47).
Les déclencheurs sont dans la migration `0001_initial`.

Deux règles lisent le stock et vivent dans la migration de `stock` (T54) :
l'unité figée dès le premier mouvement (B1) et l'archivage refusé tant qu'il
reste un solde ou du transit (B3). Le contrôle d'archivage est aussi fait par
`clean()`, pour que l'admin affiche le refus au lieu d'une erreur. De même, un
client qui a une commande non soldée ne s'archive pas : déclencheur posé par la
migration de `commandes` (B3, T83), même contrôle dans `Client.clean()` ; et un
article qui a un reste à livrer, un magasin qui a une commande non soldée (M-7, H55).

Un magasin garde toujours un entrepôt non archivé, et dit s'il vend son propre stock
(`vend_son_stock`, ADR 0023, M-22) : contrôles dans `clean()`, filet dans la base
(`0003`).
"""

from decimal import Decimal

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection, models
from django.db.models.functions import Coalesce, Length, Trim
from django.db.models.lookups import GreaterThan

from metier.erreurs import RefusMetier
from metier.referentiels import (
    controler_archivable,
    controler_article_sans_reste,
    controler_client_archivable,
    controler_dernier_depot,
    controler_magasin_sans_commande_ouverte,
    controler_passage_a_non,
    controler_unite_choisie,
)


def controler_archivage(instance: models.Model, filtre: str) -> None:
    """Refuse d'archiver `instance` si elle a un solde ou du transit (B3, H44, T54).

    Ne contrôle que le passage à « archivé », comme le déclencheur. Les modèles
    du stock sont lus sans import : `stock` dépend de `referentiels`, jamais
    l'inverse.
    """
    if not instance.archive or instance.pk is None:
        return
    modele = type(instance)
    if not modele.objects.filter(pk=instance.pk, archive=False).exists():
        return  # déjà archivé
    try:
        controler_archivable(str(instance), *etat_du_stock(filtre, instance.pk))
    except RefusMetier as refus:
        raise ValidationError(refus.message) from refus


def etat_du_stock(filtre: str, pk: int) -> tuple[bool, bool, bool]:
    """(solde non nul, transit non nul, envoi non reçu) d'un site (`filtre="site_id"`) ou
    d'un article (`"article_id"`) : ce qui empêche de l'archiver (B3), ou de dire qu'un
    magasin ne vend pas son propre stock (ADR 0023)."""
    Solde = apps.get_model("stock", "Solde")
    Mouvement = apps.get_model("stock", "Mouvement")
    solde_non_nul = Solde.objects.filter(**{filtre: pk}).exclude(quantite=0).exists()
    en_transit = (
        Mouvement.objects.filter(**{filtre: pk}, en_transit=True)
        .values("site_id", "article_id")
        .annotate(total=models.Sum("quantite"))
        .exclude(total=0)
        .exists()
    )
    # M-10 (T97) : envoi de ce site sans réception (transit sortant d'un site d'origine) ;
    # un envoi remplacé est laissé de côté, son corrigé est l'envoi à recevoir (M-20, `stock/0007`).
    transit_sortant = (
        filtre == "site_id"
        and apps.get_model("stock", "Transfert")
        .objects.filter(
            operation__site_id=pk,
            reception__isnull=True,
            operation__remplacee_par__isnull=True,
        )
        .exists()
    )
    return solde_non_nul, en_transit, transit_sortant


def controler_reste_a_livrer(instance: models.Model) -> None:
    """Refuse d'archiver un article qui a un reste à livrer, ou un site qui a une commande
    non soldée (B3, H44, H55, M-7) : les mêmes règles que les déclencheurs
    `referentiels_*_reste_a_livrer()` de `commandes/0002`.

    Reste d'une ligne = commandé − livré − annulé + repris pour erreur (M-8, M-9), comme
    `commandes/0004`.
    Les modèles des commandes sont lus sans import : `commandes` dépend de `referentiels`.
    """
    if not instance.archive or instance.pk is None:
        return
    modele = type(instance)
    if not modele.objects.filter(pk=instance.pk, archive=False).exists():
        return  # déjà archivé
    try:
        if isinstance(instance, Site):
            Commande = apps.get_model("commandes", "Commande")
            ouverte = Commande.objects.filter(
                magasin_id=instance.pk, soldee_le__isnull=True
            ).exists()
            controler_magasin_sans_commande_ouverte(str(instance), ouverte)
        else:
            controler_article_sans_reste(str(instance), lignes_ouvertes(article_id=instance.pk))
    except RefusMetier as refus:
        raise ValidationError(refus.message) from refus


def lignes_ouvertes(**filtre) -> bool:
    """Vrai si une ligne de commande non soldée, restreinte par `filtre` (`article_id`,
    `site_id`), a encore un reste à livrer (M-7, ADR 0023).

    Une sous-requête par cumul : deux `Sum` sur deux relations inverses dans un même
    `annotate` gonfleraient les sommes. Le repris pour erreur (retours de cause
    `erreur_saisie`) redevient dû (B12, H42).
    """
    LigneCommande = apps.get_model("commandes", "LigneCommande")
    livre = _somme_par_ligne(apps.get_model("commandes", "LigneLivraison"), via="livraison")
    annule = _somme_par_ligne(apps.get_model("commandes", "LigneAnnulation"), via="annulation")
    repris = _somme_par_ligne(
        apps.get_model("commandes", "LigneRetour"),
        "ligne_livraison__ligne_commande",
        via="retour",
        retour__cause="erreur_saisie",
    )
    return (
        LigneCommande.objects.filter(**filtre, commande__soldee_le__isnull=True)
        .annotate(livre=livre, annule=annule, repris=repris)
        .filter(quantite__gt=models.F("livre") + models.F("annule") - models.F("repris"))
        .exists()
    )


def _somme_par_ligne(modele, lien: str = "ligne_commande", *, via: str, **filtre) -> Coalesce:
    """Somme des quantités de `modele` liées par `lien` à une ligne de commande, restreintes
    par `filtre` (sous-requête corrélée, zéro si rien) ; documents vivants seulement : `via`
    est le détail qui porte l'opération, et un document remplacé ne compte plus (ADR 0020,
    M-19, `commandes/0009`)."""
    somme = (
        modele.objects.filter(**{lien: models.OuterRef("pk")}, **filtre)
        .filter(**{f"{via}__operation__remplacee_par__isnull": True})
        .values(lien)
        .annotate(total=models.Sum("quantite"))
        .values("total")
    )
    return Coalesce(
        models.Subquery(somme, output_field=models.DecimalField()),
        models.Value(Decimal("0")),
        output_field=models.DecimalField(),
    )


def non_vide(champ: str, nom: str) -> models.CheckConstraint:
    """CHECK qui refuse une chaîne vide ou faite d'espaces (T39)."""
    return models.CheckConstraint(
        condition=GreaterThan(Length(Trim(champ)), 0),
        name=nom,
        violation_error_message=f"Le champ « {champ} » ne peut pas être vide.",
    )


class CodeGenere(models.Model):
    """Code donné par le serveur (ADR 0017, 0018) : jamais saisi, unique, immuable.

    Un code vide est tiré d'une séquence de la base (fonctions `referentiels_code_*()`
    de la migration `0002`) juste avant l'insertion ; `full_clean()` ne le juge pas tant
    qu'il est vide. Un code déjà posé (import des articles, ADR 0017 point 2) est gardé.
    Une transaction annulée laisse un trou, jamais un doublon.
    """

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self.code_suivant()
        super().save(*args, **kwargs)

    def code_suivant(self) -> str:
        raise NotImplementedError

    def full_clean(self, exclude=None, validate_unique=True, validate_constraints=True):
        if not self.code:
            exclude = {*(exclude or ()), "code"}
        super().full_clean(exclude, validate_unique, validate_constraints)


def tirer_code(fonction: str, *arguments: str) -> str:
    """Un code neuf, tiré par la fonction SQL `fonction` (une séquence : sûr en concurrence)."""
    with connection.cursor() as curseur:
        curseur.execute(f"SELECT {fonction}({', '.join(['%s'] * len(arguments))})", arguments)
        return curseur.fetchone()[0]


def tirer_codes(fonction: str, nombre: int) -> list[str]:
    """`nombre` codes neufs, dans l'ordre de la séquence (imports en masse)."""
    if nombre == 0:
        return []
    with connection.cursor() as curseur:
        curseur.execute(
            f"SELECT {fonction}() FROM generate_series(1, %s) AS rang ORDER BY rang", [nombre]
        )
        return [code for (code,) in curseur.fetchall()]


class Unite(models.Model):
    """Unité d'un article (H14, ADR 0017) : gérée dans l'admin, nom unique et immuable.

    Les articles la désignent par son nom (clé `to_field="nom"`, T415) : la colonne
    `referentiels_article.unite` garde le nom, la règle B1 et le journal d'audit le lisent
    tel quel. Un nom ne se change pas (déclencheur) : on archive et on en crée une autre.
    """

    nom = models.CharField("nom", max_length=20, unique=True)
    archive = models.BooleanField("archivée", default=False, db_default=False)

    class Meta:
        verbose_name = "unité"
        verbose_name_plural = "unités"
        ordering = ["nom"]
        constraints = [non_vide("nom", "referentiels_unite_nom_non_vide")]

    def __str__(self) -> str:
        return self.nom


class Site(CodeGenere):
    """Lieu qui détient du stock : magasin ou dépôt (H1, H2) ; code `MAG-001` ou `DEP-001`.

    `vend_son_stock` (ADR 0023) : un magasin dit s'il vend aussi son propre stock ; à
    « non », ni stock ni ligne de commande sur lui. Un dépôt ne l'a pas (vide, CHECK). Un
    magasin enregistré sans réglage le prend à « oui », comme les magasins d'avant (T800).
    """

    class Nature(models.TextChoices):
        MAGASIN = "magasin", "magasin"
        DEPOT = "depot", "entrepôt"  # le mot affiché (ADR 0023, D2) ; la valeur reste `depot`

    code = models.CharField("code", max_length=10, unique=True)
    nom = models.CharField("nom", max_length=100, unique=True)
    nature = models.CharField("nature", max_length=10, choices=Nature.choices)
    magasin = models.ForeignKey(
        "self",
        verbose_name="magasin de rattachement",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="depots",
        help_text="Obligatoire pour un entrepôt, vide pour un magasin.",
    )
    vend_son_stock = models.BooleanField(
        "vend aussi son propre stock",
        null=True,
        blank=True,
        help_text=(
            "Magasin seulement : « oui » s'il vend aussi ce qu'il garde sur place, « non » si "
            "tout sort de ses entrepôts. Vide pour un entrepôt."
        ),
    )
    archive = models.BooleanField("archivé", default=False, db_default=False)

    class Meta:
        verbose_name = "site"
        verbose_name_plural = "sites"
        ordering = ["code"]
        permissions = [("gerer_sites", "Créer, modifier, archiver un site")]
        constraints = [
            non_vide("code", "referentiels_site_code_non_vide"),
            non_vide("nom", "referentiels_site_nom_non_vide"),
            models.CheckConstraint(
                condition=models.Q(nature__in=["magasin", "depot"]),
                name="referentiels_site_nature_valide",
            ),
            models.CheckConstraint(
                condition=models.Q(nature="magasin", magasin__isnull=True)
                | models.Q(nature="depot", magasin__isnull=False),
                name="referentiels_site_magasin_selon_nature",
                violation_error_message=(
                    "Un entrepôt est rattaché à un magasin ; un magasin n'a pas de rattachement."
                ),
            ),
            models.CheckConstraint(
                condition=models.Q(nature="magasin", vend_son_stock__isnull=False)
                | models.Q(nature="depot", vend_son_stock__isnull=True),
                name="referentiels_site_reglage_selon_nature",
                violation_error_message=(
                    "Un magasin dit s'il vend son propre stock ; un entrepôt n'a pas ce réglage."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.nom}"

    def save(self, *args, **kwargs):
        if self.nature == self.Nature.MAGASIN and self.vend_son_stock is None:
            self.vend_son_stock = True  # comme les magasins d'avant (T800)
        super().save(*args, **kwargs)

    def code_suivant(self) -> str:
        return tirer_code("referentiels_code_site", self.nature)

    def clean(self) -> None:
        # Le même contrôle que le CHECK, pour que l'admin affiche l'erreur
        # même quand `nature` est en lecture seule (T37).
        if self.nature == self.Nature.DEPOT and self.magasin_id is None:
            raise ValidationError({"magasin": "Un entrepôt doit être rattaché à un magasin."})
        if self.nature == self.Nature.MAGASIN and self.magasin_id is not None:
            raise ValidationError({"magasin": "Un magasin n'est rattaché à aucun site."})
        if self.nature == self.Nature.DEPOT and self.vend_son_stock is not None:
            raise ValidationError(
                {"vend_son_stock": "Un entrepôt n'a pas ce réglage : seul un magasin l'a."}
            )
        if self.nature == self.Nature.MAGASIN and self.vend_son_stock is None:
            if self.pk is not None:
                raise ValidationError({"vend_son_stock": "Ce champ ne peut pas être vide."})
            self.vend_son_stock = True  # comme `save()` et la base (T800), avant le CHECK
        controler_archivage(self, "site_id")
        controler_reste_a_livrer(self)
        controler_dernier_depot_garde(self)
        controler_reglage(self)


def controler_dernier_depot_garde(site: Site) -> None:
    """Le dernier entrepôt non archivé d'un magasin non archivé ne s'archive pas et ne
    change pas de magasin (ADR 0023, B1, T803) ; la base le refuse aussi (`0003`)."""
    if site.pk is None or site.nature != Site.Nature.DEPOT:
        return
    avant = Site.objects.filter(pk=site.pk).values("archive", "magasin_id").first()
    if avant is None or avant["archive"]:
        return
    if not site.archive and site.magasin_id == avant["magasin_id"]:
        return
    magasin = Site.objects.filter(pk=avant["magasin_id"], archive=False).first()
    if magasin is None:
        return  # un magasin archivé ne sert plus : ses entrepôts s'archivent
    autres = magasin.depots.filter(archive=False).exclude(pk=site.pk).count()
    try:
        controler_dernier_depot(str(magasin), autres)
    except RefusMetier as refus:
        raise ValidationError(refus.message) from refus


def controler_reglage(site: Site) -> None:
    """Passer un magasin à « ne vend pas son propre stock » exige un stock nul (transit
    compris), aucune ligne de commande ouverte sur lui et un entrepôt non archivé (ADR 0023,
    C1, T801, T802). Le droit (superutilisateur seul) se juge dans le geste
    (`referentiels/services.py`) et dans l'admin."""
    if site.pk is None or site.nature != Site.Nature.MAGASIN or site.vend_son_stock is not False:
        return
    if not Site.objects.filter(pk=site.pk, vend_son_stock=True).exists():
        return  # déjà à « non »
    solde_non_nul, en_transit, transit_sortant = etat_du_stock("site_id", site.pk)
    try:
        controler_passage_a_non(
            str(site),
            stock_non_nul=solde_non_nul or en_transit or transit_sortant,
            ligne_ouverte=lignes_ouvertes(site_id=site.pk),
            depots_non_archives=site.depots.filter(archive=False).count(),
        )
    except RefusMetier as refus:
        raise ValidationError({"vend_son_stock": refus.message}) from refus


class Article(CodeGenere):
    """Marchandise suivie : code (`ART-00001`, ou celui d'un fichier importé), nom, une seule
    unité choisie dans `Unite` (H14, ADR 0017)."""

    code = models.CharField("code", max_length=30, unique=True)
    nom = models.CharField("nom", max_length=200)
    unite = models.ForeignKey(
        Unite,
        verbose_name="unité",
        to_field="nom",
        db_column="unite",
        on_delete=models.PROTECT,
        related_name="articles",
        default="pièce",
        db_default="pièce",
        error_messages={"invalid": "Unité inconnue : « %(value)s »."},
    )
    archive = models.BooleanField("archivé", default=False, db_default=False)

    class Meta:
        verbose_name = "article"
        verbose_name_plural = "articles"
        ordering = ["code"]
        permissions = [
            ("gerer_articles", "Créer, modifier, archiver un article"),
            ("importer_referentiels", "Importer articles et clients"),
        ]
        constraints = [
            non_vide("code", "referentiels_article_code_non_vide"),
            non_vide("nom", "referentiels_article_nom_non_vide"),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.nom}"

    def code_suivant(self) -> str:
        return tirer_code("referentiels_code_article")

    def clean(self) -> None:
        nouvelle_unite = (
            self.pk is None
            or Article.objects.filter(pk=self.pk).exclude(unite_id=self.unite_id).exists()
        )
        # Le même refus que le déclencheur « unité figée » (B1), lisible dans l'admin.
        if (
            nouvelle_unite
            and self.pk is not None
            and apps.get_model("stock", "Mouvement").objects.filter(article_id=self.pk).exists()
        ):
            raise ValidationError(
                f"L'unité de « {self} » est figée : l'article a déjà des mouvements."
            )
        # Une unité archivée n'est plus choisie ; un article qui la garde reste modifiable.
        unite = Unite.objects.filter(nom=self.unite_id).first() if nouvelle_unite else None
        if unite is not None:
            try:
                controler_unite_choisie(unite.nom, unite.archive)
            except RefusMetier as refus:
                raise ValidationError({"unite": refus.message}) from refus
        controler_archivage(self, "article_id")
        controler_reste_a_livrer(self)


class Client(CodeGenere):
    """Revendeur commun à tous les magasins (H26) : code `CLI-00001` (ADR 0018), nom,
    téléphone, quartier (H27)."""

    code = models.CharField("code", max_length=20, unique=True)
    nom = models.CharField("nom", max_length=200)
    telephone = models.CharField("téléphone", max_length=30, blank=True, default="", db_default="")
    quartier = models.CharField("quartier", max_length=100, blank=True, default="", db_default="")
    archive = models.BooleanField("archivé", default=False, db_default=False)

    class Meta:
        verbose_name = "client"
        verbose_name_plural = "clients"
        ordering = ["nom"]
        permissions = [("gerer_clients", "Créer, modifier, archiver un client")]
        constraints = [
            non_vide("code", "referentiels_client_code_non_vide"),
            non_vide("nom", "referentiels_client_nom_non_vide"),
        ]

    def __str__(self) -> str:
        return self.nom

    def code_suivant(self) -> str:
        return tirer_code("referentiels_code_client")

    def clean(self) -> None:
        # Le même refus que le déclencheur de la migration de commandes (B3, T83) ;
        # Commande est lue sans import : `commandes` dépend de `referentiels`.
        if not self.archive or self.pk is None:
            return
        if not Client.objects.filter(pk=self.pk, archive=False).exists():
            return  # déjà archivé
        Commande = apps.get_model("commandes", "Commande")
        non_soldee = Commande.objects.filter(client_id=self.pk, soldee_le__isnull=True).exists()
        try:
            controler_client_archivable(str(self), non_soldee)
        except RefusMetier as refus:
            raise ValidationError(refus.message) from refus


class Societe(models.Model):
    """Fiche de la société, pour l'en-tête des documents (ADR 0029, M-26) : une seule ligne.

    Son identifiant est toujours 1 (CHECK) : une seconde ligne heurte la clé primaire. Elle ne
    se supprime pas (déclencheur de `0005`) ; le journal d'audit la suit, le logo remplacé par
    sa taille et son empreinte. Le logo est gardé dans la base, avec le type lu dans ses
    octets par `metier.societe.controler_logo` ; les deux sont posés ensemble ou vides
    ensemble (CHECK). On l'écrit par `referentiels/services.py`, sous le droit `gerer_societe`.
    """

    ID_UNIQUE = 1

    class TypeLogo(models.TextChoices):
        PNG = "image/png", "PNG"
        JPEG = "image/jpeg", "JPEG"

    id = models.BigIntegerField(primary_key=True, default=ID_UNIQUE, editable=False)
    nom = models.CharField("nom", max_length=200)
    adresse = models.CharField("adresse", max_length=300, blank=True, default="", db_default="")
    telephone = models.CharField("téléphone", max_length=30, blank=True, default="", db_default="")
    nif = models.CharField("NIF", max_length=30, blank=True, default="", db_default="")
    rccm = models.CharField("RCCM", max_length=50, blank=True, default="", db_default="")
    logo = models.BinaryField("logo", null=True, blank=True, editable=False)
    logo_type = models.CharField(
        "type du logo",
        max_length=20,
        choices=TypeLogo.choices,
        blank=True,
        default="",
        db_default="",
        editable=False,
    )

    class Meta:
        verbose_name = "société"
        verbose_name_plural = "société"
        permissions = [("gerer_societe", "Modifier la fiche de la société")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(id=1),
                name="referentiels_societe_une_seule_ligne",
                violation_error_message="La société n'a qu'une fiche.",
            ),
            non_vide("nom", "referentiels_societe_nom_non_vide"),
            models.CheckConstraint(
                condition=models.Q(logo__isnull=True, logo_type="")
                | models.Q(logo__isnull=False, logo_type__in=["image/png", "image/jpeg"]),
                name="referentiels_societe_logo_et_type",
                violation_error_message="Le logo et son type vont ensemble.",
            ),
        ]

    def __str__(self) -> str:
        return self.nom
