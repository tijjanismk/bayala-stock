"""Reste à livrer, reprise pour erreur et bornes des gestes (ADR 0008, H42, B12, T44)."""

from decimal import Decimal as D

import pytest

from metier.commandes import (
    CAUSES_ANNULATION,
    CAUSES_RETOUR,
    controler_annulation,
    controler_au_moins_une_ligne,
    controler_cause_annulation,
    controler_cause_retour,
    controler_client_pour_reprise,
    controler_ligne_une_fois,
    controler_livraison,
    controler_magasin,
    controler_retour,
    controler_retrait_de_ligne,
    controler_site_de_ligne,
    controler_site_de_livraison,
    controler_site_du_retour,
    controler_sites_du_geste,
    designer_ligne,
    designer_ligne_a_livrer,
    exiger_motif_hors_site,
    lire_motif_de_livraison,
    lire_reference,
    reste_a_livrer,
)
from metier.erreurs import RefusMetier
from metier.referentiels import (
    controler_archivable,
    controler_article_sans_reste,
    controler_client_archivable,
    controler_magasin_sans_commande_ouverte,
    controler_utilisable,
)


def test_reste_d_une_ligne_sans_geste():
    assert reste_a_livrer(
        commande=D("10"), livre=D("0"), repris_pour_erreur=D("0"), annule=D("0")
    ) == D("10")


def test_reste_apres_livraison_partielle_et_annulation():
    assert reste_a_livrer(
        commande=D("10"), livre=D("6"), repris_pour_erreur=D("0"), annule=D("4")
    ) == D("0")
    assert reste_a_livrer(
        commande=D("10"), livre=D("6"), repris_pour_erreur=D("0"), annule=D("1.5")
    ) == D("2.5")


def test_une_reprise_pour_erreur_rouvre_le_reste():
    """B12 : 10 saisis pour 8 remis ; la reprise de 2 corrige le stock et rouvre les 2 dus."""
    assert reste_a_livrer(
        commande=D("10"), livre=D("10"), repris_pour_erreur=D("0"), annule=D("0")
    ) == D("0")
    reste = reste_a_livrer(
        commande=D("10"), livre=D("10"), repris_pour_erreur=D("2"), annule=D("0")
    )
    assert reste == D("2")
    controler_livraison(reste, D("2"))
    with pytest.raises(RefusMetier, match="reste à livrer"):
        controler_livraison(reste, D("2.001"))


def test_cumuls_incoherents_refuses():
    with pytest.raises(RefusMetier, match="dépassent le commandé"):
        reste_a_livrer(commande=D("10"), livre=D("8"), repris_pour_erreur=D("0"), annule=D("3"))
    with pytest.raises(RefusMetier, match="repris pour erreur ne dépasse pas"):
        reste_a_livrer(commande=D("10"), livre=D("2"), repris_pour_erreur=D("3"), annule=D("0"))
    with pytest.raises(RefusMetier, match="« livré » n.est jamais négatif"):
        reste_a_livrer(commande=D("10"), livre=D("-1"), repris_pour_erreur=D("0"), annule=D("0"))


def test_livraison_au_dela_du_reste_refusee():
    controler_livraison(D("3"), D("3"))
    with pytest.raises(RefusMetier, match=r"reste à livrer \(3\)") as refus:
        controler_livraison(D("3"), D("4"))
    assert refus.value.details == {"reste": D("3")}


def test_annulation_au_dela_du_reste_refusee():
    controler_annulation(D("3"), D("3"))
    with pytest.raises(RefusMetier, match="annulation dépasse"):
        controler_annulation(D("3"), D("3.5"))


def test_retours_des_deux_causes_ne_depassent_pas_le_livre():
    controler_retour(D("10"), D("7"), D("3"))
    with pytest.raises(RefusMetier, match=r"reste à rendre \(3\)"):
        controler_retour(D("10"), D("7"), D("3.001"))


def test_referentiel_archive_inutilisable():
    controler_utilisable(False, "Riz brisé 50 kg")
    with pytest.raises(RefusMetier, match="« Riz brisé 50 kg » est archivé"):
        controler_utilisable(True, "Riz brisé 50 kg")


GESTES = [
    pytest.param(lambda q: controler_livraison(D("3"), q), id="livraison"),
    pytest.param(lambda q: controler_annulation(D("3"), q), id="annulation"),
    pytest.param(lambda q: controler_retour(D("10"), D("0"), q), id="retour"),
]


@pytest.mark.parametrize("geste", GESTES)
@pytest.mark.parametrize("quantite", [D("0"), D("-5"), D("-0.001")])
def test_quantite_d_un_geste_nulle_ou_negative_refusee(geste, quantite):
    with pytest.raises(RefusMetier, match="strictement positive"):
        geste(quantite)


@pytest.mark.parametrize("geste", GESTES)
@pytest.mark.parametrize("quantite", [1.0, 1, True, "1", D("NaN")])
def test_quantite_d_un_geste_hors_decimal_refusee(geste, quantite):
    with pytest.raises(RefusMetier, match="décimal exact"):
        geste(quantite)


NOMS_CUMULS = ("commande", "livre", "repris_pour_erreur", "annule")


@pytest.mark.parametrize(
    "cumuls",
    [
        (10.0, D("0.1"), D("0"), D("0")),
        (D("10"), 0.1, D("0"), D("0")),
        (D("10"), D("0"), 0, D("0")),
        (D("10"), D("0"), D("0"), D("Infinity")),
    ],
)
def test_reste_a_livrer_refuse_ce_qui_n_est_pas_un_decimal(cumuls):
    with pytest.raises(RefusMetier, match="décimal exact"):
        reste_a_livrer(**dict(zip(NOMS_CUMULS, cumuls, strict=True)))


def test_reste_negatif_donne_au_controle_refuse():
    with pytest.raises(RefusMetier, match="« reste à livrer » n.est jamais négatif"):
        controler_livraison(D("-1"), D("1"))
    with pytest.raises(RefusMetier, match="« reste à livrer » n.est jamais négatif"):
        controler_annulation(D("-1"), D("1"))


def test_deja_retourne_superieur_au_livre_est_incoherent():
    with pytest.raises(RefusMetier, match="cumuls incohérents"):
        controler_retour(D("5"), D("7"), D("1"))


def test_reste_a_livrer_n_accepte_que_des_parametres_nommes():
    with pytest.raises(TypeError):
        reste_a_livrer(D("10"), D("0"), D("0"), D("0"))


def test_referentiel_avec_stock_ou_transit_non_archivable():
    controler_archivable("Riz brisé 50 kg", solde_non_nul=False, en_transit=False)
    with pytest.raises(RefusMetier, match="a encore du stock"):
        controler_archivable("Riz brisé 50 kg", solde_non_nul=True, en_transit=False)
    with pytest.raises(RefusMetier, match="en transit"):
        controler_archivable("Riz brisé 50 kg", solde_non_nul=False, en_transit=True)


# Saisie d'une commande (M-6 ; H2, H36, H51) et archivage d'un client (B3, T83).


def test_seul_un_magasin_recoit_une_commande():
    controler_magasin(True, "M1 — Magasin")
    with pytest.raises(RefusMetier, match="est un entrepôt"):
        controler_magasin(False, "D1 — Dépôt")


def test_un_article_figure_une_fois_par_site_et_une_commande_a_au_moins_une_ligne():
    controler_ligne_une_fois(1, 3, {(2, 3)})  # un autre article
    controler_ligne_une_fois(1, 3, {(1, 7)})  # le même article, un autre site : deux lignes
    with pytest.raises(RefusMetier, match="une fois par site"):
        controler_ligne_une_fois(1, 3, {(1, 3), (2, 3)})
    controler_au_moins_une_ligne(1)
    with pytest.raises(RefusMetier, match="au moins une ligne"):
        controler_au_moins_une_ligne(0)


def test_la_derniere_ligne_ne_se_retire_pas():
    controler_retrait_de_ligne(2)
    with pytest.raises(RefusMetier, match="dernière ligne"):
        controler_retrait_de_ligne(1)


def test_un_client_qui_a_une_commande_non_soldee_ne_s_archive_pas():
    controler_client_archivable("Awa Traoré", False)
    with pytest.raises(RefusMetier, match="commande ouverte"):
        controler_client_archivable("Awa Traoré", True)


# Livraison et archivage (M-7 ; H2, H55, B3)


def test_le_magasin_de_la_commande_et_ses_depots_la_livrent():
    controler_site_de_livraison(3, None, 3, "Magasin du marché")  # le magasin
    controler_site_de_livraison(7, 3, 3, "Magasin du marché")  # un de ses dépôts (ADR 0015)


@pytest.mark.parametrize(
    ("site_id", "rattachement_id"),
    [
        (4, None),  # un autre magasin
        (8, 4),  # un dépôt d'un autre magasin
        (None, None),
        (True, 3),  # id mal formé : jamais égal
        ("3", None),
    ],
)
def test_aucun_autre_site_ne_livre_la_commande(site_id, rattachement_id):
    with pytest.raises(RefusMetier, match="Seuls le magasin de la commande, « Magasin du marché »"):
        controler_site_de_livraison(site_id, rattachement_id, 3, "Magasin du marché")


# Site de chaque ligne et livraison depuis son site (M-21, ADR 0022)


def test_le_site_d_une_ligne_est_le_magasin_de_la_commande_ou_l_un_de_ses_depots():
    controler_site_de_ligne(3, None, 3, "Magasin du marché")  # le magasin
    controler_site_de_ligne(7, 3, 3, "Magasin du marché")  # un de ses dépôts


@pytest.mark.parametrize(
    ("site_id", "rattachement_id"),
    [(4, None), (8, 4), (None, None), (True, 3), ("3", None)],
)
def test_aucun_autre_site_n_est_le_site_d_une_ligne(site_id, rattachement_id):
    with pytest.raises(RefusMetier, match="Une ligne se prend au magasin de la commande"):
        controler_site_de_ligne(site_id, rattachement_id, 3, "Magasin du marché")


def test_une_ligne_est_designee_par_son_article_et_son_site():
    assert designer_ligne([3], None) == 3  # une seule ligne : l'article suffit
    assert designer_ligne([3, 7], 7) == 7
    with pytest.raises(RefusMetier, match="plusieurs lignes"):
        designer_ligne([3, 7], None)  # jamais deviné
    with pytest.raises(RefusMetier, match="à ce site"):
        designer_ligne([3], 7)
    with pytest.raises(RefusMetier, match="pas dans la commande"):
        designer_ligne([], None)


def test_une_ligne_se_livre_depuis_son_site_sinon_depuis_la_ligne_unique_de_l_article():
    assert designer_ligne_a_livrer([3], 3) == 3  # depuis son site
    assert designer_ligne_a_livrer([3, 7], 7) == 7
    assert designer_ligne_a_livrer([3], 7) == 3  # un autre site : la ligne unique
    with pytest.raises(RefusMetier, match="plusieurs lignes"):
        designer_ligne_a_livrer([3, 7], 9)  # ambigu : jamais deviné
    with pytest.raises(RefusMetier, match="pas dans la commande"):
        designer_ligne_a_livrer([], 3)


def test_un_autre_site_que_celui_de_la_ligne_est_au_superutilisateur_avec_un_motif():
    exiger_motif_hors_site(True, "Dépôt vide, le client attend")
    with pytest.raises(RefusMetier, match="superutilisateur") as sans_droit:
        exiger_motif_hors_site(False, "Dépôt vide")
    assert sans_droit.value.details["droit"] == "superutilisateur"  # 403
    with pytest.raises(RefusMetier, match="motif") as sans_motif:
        exiger_motif_hors_site(True, None)
    assert "droit" not in sans_motif.value.details  # 422


def test_le_motif_d_une_livraison_se_lit_bords_retires():
    assert lire_motif_de_livraison("  Dépôt vide ") == "Dépôt vide"
    assert lire_motif_de_livraison("   ") is None
    assert lire_motif_de_livraison(None) is None
    with pytest.raises(RefusMetier, match="texte"):
        lire_motif_de_livraison(3)


def test_un_geste_de_livraison_touche_chaque_site_une_seule_fois():
    controler_sites_du_geste([3])
    controler_sites_du_geste([3, 7])
    with pytest.raises(RefusMetier, match="au moins un article"):
        controler_sites_du_geste([])
    with pytest.raises(RefusMetier, match="une fois dans un geste"):
        controler_sites_du_geste([3, 7, 3])


def test_un_article_qui_a_un_reste_ou_un_magasin_qui_a_une_commande_ouverte_ne_s_archive_pas():
    controler_article_sans_reste("Riz brisé 50 kg", False)
    with pytest.raises(RefusMetier, match="reste à livrer"):
        controler_article_sans_reste("Riz brisé 50 kg", True)
    controler_magasin_sans_commande_ouverte("Magasin du marché", False)
    with pytest.raises(RefusMetier, match="commande ouverte"):
        controler_magasin_sans_commande_ouverte("Magasin du marché", True)


# Cause d'une annulation (M-8, B11, H43)


@pytest.mark.parametrize("cause", ["rupture", "client", "erreur"])
def test_une_cause_connue_est_acceptee(cause):
    assert controler_cause_annulation(cause) == cause


@pytest.mark.parametrize("cause", [None, "", "Rupture", "rupture ", "autre", 1, ["rupture"]])
def test_une_cause_absente_ou_inconnue_est_refusee(cause):
    with pytest.raises(RefusMetier, match="rupture, client ou erreur"):
        controler_cause_annulation(cause)


def test_les_trois_causes_de_h43():
    assert CAUSES_ANNULATION == ("rupture", "client", "erreur")


# Retour (M-9, B12, H32, H42, H57)


@pytest.mark.parametrize("cause", ["client", "erreur_saisie"])
def test_une_cause_de_retour_connue_est_acceptee(cause):
    assert controler_cause_retour(cause) == cause


@pytest.mark.parametrize("cause", [None, "", "Client", "erreur", "rupture", 1, ["client"]])
def test_une_cause_de_retour_absente_ou_inconnue_est_refusee(cause):
    with pytest.raises(RefusMetier, match="client ou erreur_saisie"):
        controler_cause_retour(cause)


def test_les_deux_causes_de_retour():
    assert CAUSES_RETOUR == ("client", "erreur_saisie")


def test_seul_le_magasin_qui_a_livre_recoit_le_retour():
    controler_site_du_retour(3, 3, "Magasin du marché")
    for autre in (4, "3", None, True):
        with pytest.raises(RefusMetier, match="« Magasin du marché », reçoit son retour"):
            controler_site_du_retour(autre, 3, "Magasin du marché")


def test_une_reprise_pour_un_client_archive_est_refusee():
    controler_client_pour_reprise(False, "Awa Traoré")
    with pytest.raises(RefusMetier, match="« Awa Traoré » est archivé.*H57"):
        controler_client_pour_reprise(True, "Awa Traoré")


def test_un_retour_jusqu_au_livre_passe_au_dela_est_refuse():
    controler_retour(D("10"), D("6"), D("4"))
    with pytest.raises(RefusMetier, match=r"reste à rendre \(4\)"):
        controler_retour(D("10"), D("6"), D("4.001"))


# Référence de la commande (M-17, ADR 0019)


@pytest.mark.parametrize("vide", [None, "", "   ", "\t\n "])
def test_une_reference_vide_ou_absente_devient_nulle(vide):
    assert lire_reference(vide) is None


def test_une_reference_perd_ses_bords_et_garde_l_interieur():
    assert lire_reference("  FAC 2026-0042 \n") == "FAC 2026-0042"


def test_une_reference_de_cinquante_caracteres_passe_cinquante_et_un_est_refuse():
    assert lire_reference("A" * 50) == "A" * 50
    assert lire_reference(" " + "A" * 50 + " ") == "A" * 50  # les bords ne comptent pas
    with pytest.raises(RefusMetier, match="50 caractères"):
        lire_reference("A" * 51)


@pytest.mark.parametrize("autre", [42, 4.5, True, b"FAC", ["FAC"]])
def test_une_reference_qui_n_est_pas_du_texte_est_refusee(autre):
    with pytest.raises(RefusMetier, match="texte"):
        lire_reference(autre)
