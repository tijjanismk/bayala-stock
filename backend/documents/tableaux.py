"""Tableaux imprimés des fiches et rapports, à partir des lignes du serveur."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from itertools import islice

from django.db.models import QuerySet
from django.utils import timezone
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import LongTable, PageBreak, Paragraph, TableStyle

from metier.erreurs import RefusMetier
from rapports.export import LARGEURS, Colonne

from .ecriture import date_courte, quantite_lisible, texte
from .pdf import (
    FILET,
    FOND_DES_EN_TETES,
    Document,
    Format,
    Mise,
    entete_de_la_societe,
    fabriquer,
    reponse_pdf,
)

MAX_LIGNES_PDF = 5_000
LIGNES_PAR_TABLEAU = 48
GENRES_NUMERIQUES = {"quantite", "entier"}
TITRES_PDF = {"en_transit": "Incidence"}
MARGE_HORIZONTALE_CELLULE = 4
MARGE_VERTICALE_CELLULE = 3
MESSAGE_TROP_DE_LIGNES_PDF = (
    "Le PDF dépasse 5 000 lignes. Réduisez la période, ajoutez un filtre ou exportez en Excel."
)

# Les rapports très larges gardent tous les renseignements utiles dans des cellules
# à plusieurs lignes, pour que les références et les quantités restent lisibles en A5.
PRESENTATIONS = {
    "mouvements": {
        "Dates": ("date_reelle", "date_saisie", "saisi_apres_coup"),
        "Site et article": ("site_nom", "site_code", "article_nom", "article_code"),
        "Stock": ("entree", "sortie", "stock_apres", "en_transit", "quantite"),
        "Document": (
            "nature_libelle",
            "numero",
            "commande_numero",
            "client_nom",
            "deplacement_numero",
            "origine_code",
            "destination_code",
        ),
        "Traçabilité": (
            "auteur",
            "motif",
            "reference",
            "document_etat",
            "annule_numero",
            "remplacant_numero",
            "remplace_numero",
        ),
    },
    "corrections": {
        "Dates": ("date_reelle", "date_saisie"),
        "Site": ("site_nom", "site_code"),
        "Article": ("article_nom", "article_code"),
        "Quantité": ("quantite",),
        "Correction": ("numero", "auteur", "motif", "reference"),
    },
    "retours": {
        "Dates": ("date_reelle", "date_saisie"),
        "Retour": ("numero", "commande_numero", "livraison_numero"),
        "Client et site": ("client_nom", "client_quartier", "site_nom", "site_code"),
        "Quantités": ("articles", "quantite"),
        "Traçabilité": (
            "cause_libelle",
            "motif",
            "auteur",
            "document_etat",
            "remplacant_numero",
            "remplace_numero",
        ),
    },
    "commandes": {
        "Commande": ("commande_numero", "date_reelle", "commande_reference", "soldee"),
        "Client": ("client_nom", "client_quartier", "magasin_code"),
        "Article et sites": (
            "article_nom",
            "article_code",
            "unite",
            "site_code",
            "sites_livraison",
        ),
        "Quantités": ("commandee", "livre", "annule", "retourne", "reste"),
    },
    "client": {
        "Magasin": ("magasin_nom", "magasin_code"),
        "Article": ("article_nom", "article_code", "unite"),
        "Quantités": ("commandee", "livre", "annule", "retourne", "reste"),
        "Commandes": ("commandes",),
    },
    "audit": {
        "Modification": ("quand", "table_libelle", "objet_id", "action_libelle", "auteur_nom"),
        "Avant": ("avant_texte",),
        "Après": ("apres_texte",),
    },
    "fiche_commande": {
        "Article et site": ("article_nom", "article_code", "site_nom", "unite"),
        "Commandé et livré": ("quantite", "livre"),
        "Suivi": ("annule", "repris", "reste"),
    },
    "fiche_inventaire": {
        "Article": ("nom", "code", "unite"),
        "Quantités": ("quantite_comptee", "stock_lu", "ecart"),
        "Comptage": ("etat", "auteur", "compte_le", "operation_numero"),
    },
}


class _Cellule(Paragraph):
    def wrap(self, availWidth, availHeight):
        # Les cellules de texte ont une largeur fixe. ReportLab peut demander
        # la même mesure plusieurs fois avant de dessiner une page.
        if hasattr(self, "blPara") and self.width == availWidth:
            return self.width, self.height
        return super().wrap(availWidth, availHeight)


def lignes_bornees(lignes: Iterable[Mapping]) -> list[Mapping]:
    """Lit juste de quoi reconnaître le dépassement, même sur une requête volumineuse."""
    limite = MAX_LIGNES_PDF + 1
    valeurs = list(lignes[:limite] if isinstance(lignes, QuerySet) else islice(lignes, limite))
    if len(valeurs) > MAX_LIGNES_PDF:
        raise RefusMetier(MESSAGE_TROP_DE_LIGNES_PDF)
    return valeurs


def _valeur(colonne: Colonne, valeur) -> str:
    if valeur is None or valeur == "":
        return ""
    if colonne.cle == "en_transit":
        return "Ne change pas le stock" if valeur else ""
    if colonne.genre == "date_heure":
        return date_courte(valeur)
    if colonne.genre == "jour":
        jour = valeur if isinstance(valeur, date) else date.fromisoformat(valeur)
        return f"{jour:%d/%m/%Y}"
    if colonne.genre in GENRES_NUMERIQUES:
        return quantite_lisible(str(valeur))
    if colonne.genre == "oui_non":
        return "Oui" if valeur else "Non"
    return str(valeur)


def _bloquer_colonnes(colonnes, profil):
    seules = [(c.titre, [c]) for c in colonnes]
    if profil == "bilan":
        # Les natures de mouvement sont fournies par le bilan. On garde leurs libellés.
        return [
            ("Article", colonnes[:3]),
            seules[3],
            ("Mouvements", colonnes[4:-1]),
            seules[-1],
        ]
    definition = PRESENTATIONS.get(profil)
    if not definition:
        return seules
    par_cle = {c.cle: c for c in colonnes}
    blocs = [
        (titre, [par_cle.pop(cle) for cle in cles if cle in par_cle])
        for titre, cles in definition.items()
    ]
    return [(titre, groupe) for titre, groupe in blocs if groupe] + [
        (c.titre, [c]) for c in par_cle.values()
    ]


def tableaux(mise: Mise, colonnes: Sequence[Colonne], lignes, profil: str = ""):
    blocs = _bloquer_colonnes(colonnes, profil)
    entetes = [_Cellule(texte(titre), mise.gras) for titre, _ in blocs]
    rangs = [entetes]
    minimums = [20.0] * len(blocs)
    for ligne in lignes:
        cellules = []
        for i, (_, groupe) in enumerate(blocs):
            valeurs = [(c, _valeur(c, ligne.get(c.cle))) for c in groupe]
            for c, valeur in valeurs:
                if c.genre in GENRES_NUMERIQUES:
                    minimums[i] = max(
                        minimums[i],
                        stringWidth(valeur, mise.normal.fontName, mise.normal.fontSize)
                        + 2 * MARGE_HORIZONTALE_CELLULE
                        + 1,
                    )
            if len(groupe) == 1:
                c, valeur = valeurs[0]
                multiligne = c.genre == "texte_multiligne"
                style = mise.a_droite if multiligne or c.genre in GENRES_NUMERIQUES else mise.normal
                contenu = texte(valeur)
                if multiligne:
                    contenu = contenu.replace("\n", "<br/>")
                cellules.append(_Cellule(contenu, style))
            else:
                details = []
                for c, valeur in valeurs:
                    if not valeur:
                        continue
                    titre = texte(TITRES_PDF.get(c.cle, c.titre))
                    contenu = texte(valeur)
                    if c.genre in GENRES_NUMERIQUES:
                        contenu = f"<nobr>{contenu}</nobr>"
                    details.append(f"<b>{titre} :</b> {contenu}")
                cellules.append(_Cellule("<br/>".join(details), mise.normal))
        rangs.append(cellules)

    poids = [max(c.largeur or LARGEURS.get(c.genre, 12) for c in groupe) for _, groupe in blocs]
    largeur = mise.largeur - 12  # marges du cadre Platypus
    unite = largeur / sum(poids)
    largeurs = [unite * p for p in poids]
    reste = largeur - sum(minimums)
    if reste > 0:
        disponibles = [
            max(0, part - minimum) for part, minimum in zip(largeurs, minimums, strict=True)
        ]
        proportion = reste / sum(disponibles)
        largeurs = [
            minimum + part * proportion for minimum, part in zip(minimums, disponibles, strict=True)
        ]
    style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), FOND_DES_EN_TETES),
            ("LINEBELOW", (0, 0), (-1, -1), 0.35, FILET),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), MARGE_HORIZONTALE_CELLULE),
            ("RIGHTPADDING", (0, 0), (-1, -1), MARGE_HORIZONTALE_CELLULE),
            ("TOPPADDING", (0, 0), (-1, -1), MARGE_VERTICALE_CELLULE),
            ("BOTTOMPADDING", (0, 0), (-1, -1), MARGE_VERTICALE_CELLULE),
        ]
    )
    # À chaque page, ReportLab recopie le tableau restant. Le fractionner
    # par lots évite de recopier des milliers de lignes à chaque saut.
    for debut in range(1, len(rangs), LIGNES_PAR_TABLEAU):
        if debut > 1:
            yield PageBreak()
        fin = debut + LIGNES_PAR_TABLEAU
        yield LongTable(
            [entetes, *rangs[debut:fin]],
            colWidths=largeurs,
            style=style,
            repeatRows=1,
            splitInRow=1,
        )


def etiquettes(mise: Mise, renseignements):
    return [
        Paragraph(f"<b>{texte(nom)} :</b> {texte(valeur)}", mise.normal)
        for nom, valeur in renseignements
        if valeur is not None and valeur != ""
    ]


def imprimer_tableau(
    nom: str,
    document: Document,
    format: Format,
    colonnes,
    lignes,
    *,
    renseignements=(),
    sous_totaux=None,
    profil="",
    en_largeur=False,
):
    def contenu(mise: Mise):
        blocs = etiquettes(mise, renseignements)
        if sous_totaux:
            cles = list(next((t["quantites"] for t in sous_totaux if t.get("quantites")), {}))
            titre_de = {c.cle: c.titre for c in colonnes}
            colonnes_totaux = [
                Colonne("libelle", "Groupe", largeur=32),
                Colonne("lignes", "Lignes", "entier"),
            ]
            if any(t.get("commandes") is not None for t in sous_totaux):
                colonnes_totaux.append(Colonne("commandes", "Commandes", "entier"))
            colonnes_totaux.extend(Colonne(c, titre_de.get(c, c), "quantite") for c in cles)
            totaux = [{**t, **(t.get("quantites") or {})} for t in sous_totaux]
            blocs.append(Paragraph("Sous-totaux", mise.intertitre))
            blocs.extend(tableaux(mise, colonnes_totaux, totaux))
        blocs.append(Paragraph("Lignes du document", mise.intertitre))
        if lignes:
            blocs.extend(tableaux(mise, colonnes, lignes, profil))
        else:
            blocs.append(Paragraph("Aucune ligne.", mise.normal))
        return blocs

    return reponse_pdf(
        fabriquer(
            format,
            document,
            contenu,
            imprime_le=timezone.now(),
            entete=entete_de_la_societe(),
            en_largeur=en_largeur,
        ),
        nom,
    )
