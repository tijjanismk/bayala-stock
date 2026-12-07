"""Fiches PDF des commandes, déplacements et inventaires (A-34)."""

from rapports.export import Colonne

from .ecriture import date_courte
from .pdf import Document, Format
from .tableaux import imprimer_tableau, lignes_bornees

ARTICLES = (Colonne("nom", "Article", largeur=30), Colonne("code", "Code", largeur=12))
ETATS_DE_LIGNE = {
    "a_valider": "À valider",
    "a_recompter": "À recompter",
    "validee": "Validée",
}


def _date(moment):
    return date_courte(moment) if moment else None


def _fiche(titre, detail, format, colonnes, renseignements, *, lignes=None, profil=""):
    numero = detail["numero"]
    return imprimer_tableau(
        numero,
        Document(titre, numero),
        format,
        colonnes,
        lignes_bornees(detail["lignes"] if lignes is None else lignes),
        renseignements=renseignements,
        profil=profil,
        en_largeur=bool(profil),
    )


def commande_pdf(detail: dict, format: Format):
    colonnes = (
        Colonne("article_nom", "Article", largeur=28),
        Colonne("article_code", "Code", largeur=12),
        Colonne("site_nom", "Site"),
        Colonne("unite", "Unité", largeur=10),
        Colonne("quantite", "Commandé", "quantite"),
        Colonne("livre", "Livré", "quantite"),
        Colonne("annule", "Annulé", "quantite"),
        Colonne("repris", "Repris", "quantite"),
        Colonne("reste", "Reste à livrer", "quantite"),
    )
    return _fiche(
        "Fiche de commande",
        detail,
        format,
        colonnes,
        [
            ("Client", detail["client_nom"]),
            ("Magasin", detail["magasin_nom"]),
            ("Date de la commande", _date(detail["date_reelle"])),
            ("Date de saisie", _date(detail["date_saisie"])),
            ("Référence", detail["reference"]),
            ("État", "Terminée" if detail["soldee_le"] else "Ouverte"),
        ],
        profil="fiche_commande",
    )


def deplacement_pdf(detail: dict, format: Format):
    return _fiche(
        "Fiche de déplacement",
        detail,
        format,
        (
            *ARTICLES,
            Colonne("quantite", "Quantité", "quantite"),
            Colonne("unite", "Unité", largeur=12),
        ),
        [
            ("Origine", detail["origine_nom"]),
            ("Destination", detail["destination_nom"]),
            (
                "État",
                {"brouillon": "Brouillon", "valide": "Validé", "rejete": "Rejeté"}[detail["etat"]],
            ),
            ("Auteur", detail["auteur"]),
            ("Créé le", _date(detail["cree_le"])),
            ("Date réelle", _date(detail["date_reelle"])),
            ("Décidé le", _date(detail["decide_le"])),
            ("Décidé par", detail["validateur"]),
            ("Motif du rejet", detail["motif_rejet"]),
            ("Envoi", detail["envoi_numero"]),
            ("Réception", detail["reception_numero"]),
        ],
    )


def inventaire_pdf(detail: dict, format: Format):
    colonnes = (
        *ARTICLES,
        Colonne("unite", "Unité", largeur=10),
        Colonne("quantite_comptee", "Compté", "quantite"),
        Colonne("stock_lu", "Stock lu", "quantite"),
        Colonne("ecart", "Écart", "quantite"),
        Colonne("etat", "État", largeur=17),
        Colonne("auteur", "Auteur", largeur=16),
        Colonne("compte_le", "Compté le", "date_heure"),
        Colonne("operation_numero", "Opération", largeur=13),
    )
    lignes = ({**ligne, "etat": ETATS_DE_LIGNE[ligne["etat"]]} for ligne in detail["lignes"])
    return _fiche(
        "Fiche d'inventaire",
        detail,
        format,
        colonnes,
        [
            ("Site", detail["site_nom"]),
            ("État", "Clos" if detail["etat"] == "clos" else "Ouvert"),
            ("Auteur", detail["auteur"]),
            ("Ouvert le", _date(detail["ouvert_le"])),
            ("Clos le", _date(detail["clos_le"])),
            ("Clos par", detail["clos_par"]),
        ],
        lignes=lignes,
        profil="fiche_inventaire",
    )
