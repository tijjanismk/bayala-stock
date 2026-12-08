import { Link } from "react-router";
import { Icone, type NomIcone } from "@/components/Icone";
import { estPermise } from "@/coque/menu";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import { cn } from "@/lib/utils";
import { CHEMIN_NOUVEAU_RETOUR } from "@/pages/commandes/liste-retours";
import { DROIT_RETOUR } from "@/pages/commandes/retour";
import { EtatServeur } from "@/pages/EtatServeur";

type Tuile = {
  /** Entrée du menu dont la tuile reprend le droit (T268). */
  id: string;
  /**
   * Le droit du geste, quand l'entrée du menu n'en demande pas : « Retours »
   * du menu est une liste lue sans droit, la tuile reste la saisie (E-34).
   */
  droit?: string;
  texte: string;
  detail: string;
  chemin: string;
  icone: NomIcone;
};

// Les gestes en tuiles (règle 1 de docs/interface.md), dans l'ordre de la
// maquette d'un magasin, filtrés par les droits comme le menu (T268) ; les
// compteurs (« 37 commandes à livrer ») viendront avec les écrans qui les
// fournissent.
const TUILES: Tuile[] = [
  {
    id: "commande-nouvelle",
    texte: "Nouvelle commande",
    detail: "Un client, ses articles, ses quantités",
    chemin: "/commandes/nouvelle",
    icone: "nouvelle-commande",
  },
  {
    id: "livrer",
    texte: "Livrer",
    detail: "Remettre une commande au client",
    chemin: "/livrer",
    icone: "livrer",
  },
  {
    id: "entree",
    texte: "Entrée",
    detail: "Marchandise qui arrive",
    chemin: "/entree",
    icone: "entree",
  },
  {
    id: "deplacement-nouveau",
    texte: "Déplacer de la marchandise",
    detail: "D'un site à un autre, en brouillon",
    chemin: "/deplacements/nouveau",
    icone: "envoyer",
  },
  {
    id: "deplacements",
    texte: "Déplacements",
    detail: "Brouillons à valider, validés, rejetés",
    chemin: "/deplacements",
    icone: "recevoir",
  },
  {
    id: "retours",
    droit: DROIT_RETOUR,
    texte: "Retour",
    detail: "Marchandise rendue par un client",
    chemin: CHEMIN_NOUVEAU_RETOUR,
    icone: "retour",
  },
  {
    id: "correction",
    texte: "Correction",
    detail: "Ajuster le stock, avec un motif",
    chemin: "/correction",
    icone: "correction",
  },
  {
    id: "stock",
    texte: "Stock",
    detail: "Ce qu'il y a sur le site",
    chemin: "/stock",
    icone: "stock",
  },
  {
    id: "rapports",
    texte: "Rapports",
    detail: "Imprimer, exporter en Excel",
    chemin: "/rapports",
    icone: "rapport",
  },
];

/**
 * Les tuiles permises ; la première est la tuile principale : « Nouvelle
 * commande », sinon « Entrée » (accueil d'un dépôt, maquette `accueil-depot`).
 * Hors de la garde de session (tests des écrans, T265), toutes les tuiles.
 */
function tuilesPermises(
  droits: readonly string[] | null,
  superutilisateur = false,
): Tuile[] {
  const permises = droits
    ? TUILES.filter(
        (tuile) =>
          estPermise(tuile.id, droits, superutilisateur) &&
          (!tuile.droit || droits.includes(tuile.droit)),
      )
    : TUILES;
  const principale =
    permises.find((tuile) => tuile.id === "commande-nouvelle") ??
    permises.find((tuile) => tuile.id === "entree");
  return principale
    ? [principale, ...permises.filter((tuile) => tuile !== principale)]
    : permises;
}

export function Accueil() {
  const session = useSession();
  const tuiles = tuilesPermises(
    session?.moi.droits ?? null,
    session?.moi.superutilisateur,
  );
  const principale = tuiles.find(
    (tuile) => tuile.id === "commande-nouvelle" || tuile.id === "entree",
  );
  return (
    <Page titre="Que voulez-vous faire ?">
      <nav aria-label="Gestes">
        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-[repeat(auto-fill,minmax(12rem,1fr))]">
          {tuiles.map((tuile) => (
            <li
              key={tuile.chemin}
              className={cn(tuile === principale && "col-span-2")}
            >
              <Link
                to={tuile.chemin}
                className={cn(
                  "flex h-full min-h-24 flex-col gap-1 rounded-xl border p-3 no-underline",
                  tuile === principale
                    ? "flex-row items-center gap-3 border-bleu bg-bleu text-blanc hover:bg-bleu-fonce"
                    : "border-trait bg-card text-foreground hover:border-bleu hover:bg-bleu-pale",
                )}
              >
                <Icone
                  nom={tuile.icone}
                  className={cn("size-7", tuile !== principale && "text-bleu")}
                />
                <span className="min-w-0">
                  <span className="block font-bold [overflow-wrap:anywhere]">
                    {tuile.texte}
                  </span>
                  <span
                    className={cn(
                      "block text-sm",
                      tuile === principale
                        ? "text-blanc"
                        : "text-muted-foreground",
                    )}
                  >
                    {tuile.detail}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <EtatServeur />
    </Page>
  );
}
