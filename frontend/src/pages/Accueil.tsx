import { Link } from "react-router";
import { Icone, type NomIcone } from "@/components/Icone";
import { Page } from "@/coque/Page";
import { cn } from "@/lib/utils";
import { EtatServeur } from "@/pages/EtatServeur";

type Tuile = {
  texte: string;
  detail: string;
  chemin: string;
  icone: NomIcone;
  principale?: boolean;
};

// Les gestes en tuiles (règle 1 de docs/interface.md), dans l'ordre de la
// maquette d'un magasin. E-1b les filtre par les droits ; les compteurs
// (« 37 commandes à livrer ») viendront avec les écrans qui les fournissent.
const TUILES: Tuile[] = [
  {
    texte: "Nouvelle commande",
    detail: "Un client, ses articles, ses quantités",
    chemin: "/commandes/nouvelle",
    icone: "commande",
    principale: true,
  },
  {
    texte: "Livrer",
    detail: "Remettre une commande au client",
    chemin: "/livrer",
    icone: "livrer",
  },
  {
    texte: "Recevoir un transfert",
    detail: "Marchandise venue d'un autre site",
    chemin: "/transferts/arrivees",
    icone: "recevoir",
  },
  {
    texte: "Envoyer un transfert",
    detail: "Marchandise vers un autre site",
    chemin: "/transferts/envoi",
    icone: "envoyer",
  },
  {
    texte: "Entrée",
    detail: "Marchandise qui arrive",
    chemin: "/entree",
    icone: "entree",
  },
  {
    texte: "Retour",
    detail: "Marchandise rendue par un client",
    chemin: "/retours",
    icone: "retour",
  },
  {
    texte: "Stock",
    detail: "Ce qu'il y a sur le site",
    chemin: "/stock",
    icone: "stock",
  },
  {
    texte: "Rapports",
    detail: "Imprimer, exporter en Excel",
    chemin: "/rapports",
    icone: "rapport",
  },
];

export function Accueil() {
  return (
    <Page titre="Que voulez-vous faire ?">
      <nav aria-label="Gestes">
        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-[repeat(auto-fill,minmax(12rem,1fr))]">
          {TUILES.map((tuile) => (
            <li
              key={tuile.chemin}
              className={cn(tuile.principale && "col-span-2")}
            >
              <Link
                to={tuile.chemin}
                className={cn(
                  "flex h-full min-h-28 flex-col gap-1 rounded-xl border p-4 no-underline",
                  tuile.principale
                    ? "flex-row items-center gap-3 border-bleu bg-bleu text-blanc hover:bg-bleu-fonce"
                    : "border-trait bg-card text-foreground hover:border-bleu hover:bg-bleu-pale",
                )}
              >
                <Icone
                  nom={tuile.icone}
                  className={cn("size-7", !tuile.principale && "text-bleu")}
                />
                <span className="min-w-0">
                  <span className="block font-bold [overflow-wrap:anywhere]">
                    {tuile.texte}
                  </span>
                  <span
                    className={cn(
                      "block text-sm",
                      tuile.principale ? "text-blanc" : "text-muted-foreground",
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
