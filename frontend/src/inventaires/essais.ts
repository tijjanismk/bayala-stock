import type {
  InventaireDetail,
  InventaireValide,
  LigneInventaire,
} from "@/inventaires/donnees";

// Données d'essai des écrans de l'inventaire (E-33) : ce que le serveur rend
// vraiment (stock/api_inventaires.py, config/erreurs.py). Le faux serveur, les
// sites et la session viennent de `deplacements/essais`.

export const DROIT_SAISIR = "stock.saisir_inventaire";
export const DROIT_VALIDER = "stock.valider_inventaire";

/** Le refus d'une ligne à recompter, tel que le service l'écrit. */
export const A_RECOMPTER =
  "Article 01 (ART-01) : l'article a bougé sur le site depuis son comptage : recomptez la ligne.";

type Lieu = { id: number; code: string; nom: string };

/** Une ligne comptée : 37 pour 40 lus, à valider, sauf ce que `autres` change. */
export function ligne(
  rang: number,
  autres: Partial<LigneInventaire> = {},
): LigneInventaire {
  return {
    id: 500 + rang,
    article_id: 100 + rang,
    code: `ART-0${rang}`,
    nom: `Article 0${rang}`,
    unite: "sac",
    quantite_comptee: "37.000",
    stock_lu: "40.000",
    ecart: "-3.000",
    etat: "a_valider",
    compte_le: "2026-12-03T09:50:00Z",
    saisi_le: "2026-12-03T09:50:00Z",
    auteur: "awa",
    valide_par: null,
    valide_le: null,
    operation_id: null,
    operation_numero: null,
    ...autres,
  };
}

/** Un inventaire ouvert sur `site` (Médine par défaut), avec ces lignes. */
export function inventaire(
  lignes: LigneInventaire[] = [],
  id = 3,
  site: Lieu = { id: 1, code: "MAG-001", nom: "Médine" },
): InventaireDetail {
  return {
    id,
    numero: `CPT-${id}`,
    etat: "ouvert",
    site_id: site.id,
    site_code: site.code,
    site_nom: site.nom,
    auteur: "awa",
    ouvert_le: "2026-12-03T08:15:00Z",
    clos_par: null,
    clos_le: null,
    articles: lignes.length,
    articles_valides: lignes.filter((l) => l.etat === "validee").length,
    lignes,
  };
}

/** Le même, clos : la réponse 200 de la clôture. */
export function clos(ouvert: InventaireDetail): InventaireDetail {
  return {
    ...ouvert,
    etat: "clos",
    clos_par: "moussa",
    clos_le: "2026-12-03T11:00:00Z",
  };
}

/** Une ligne validée par l'opération `operation` (aucune : validée sans écart). */
export function validee(
  depart: LigneInventaire,
  operation: number | null = 42,
): LigneInventaire {
  return {
    ...depart,
    etat: "validee",
    valide_par: "moussa",
    valide_le: "2026-12-03T10:00:00Z",
    operation_id: operation,
    operation_numero: operation === null ? null : `INV-${operation}`,
  };
}

/** La réponse 200 d'une validation : l'inventaire relu et ce qu'elle a fait. */
export function reponseDeValidation(
  rendu: InventaireDetail,
  autres: Partial<InventaireValide> = {},
): InventaireValide {
  return {
    ...rendu,
    operation_id: 42,
    operation_numero: "INV-42",
    validees: rendu.lignes.filter((l) => l.etat === "validee").map((l) => l.id),
    refusees: [],
    deja_enregistree: false,
    ...autres,
  };
}

/** Une ligne refusée par la validation, dans la forme des refus de ligne (T74). */
export function refusee(rang: number, message: string) {
  return {
    rang,
    article_id: 100 + rang,
    code: `ART-0${rang}`,
    nom: `Article 0${rang}`,
    site_id: 1,
    en_transit: false,
    message,
    disponible: null,
    manque: null,
    present_suffit: null,
  };
}
