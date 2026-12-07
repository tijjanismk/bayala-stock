import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { useNavigate } from "react-router";
import { Icone, type NomIcone } from "@/components/Icone";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import type { GroupeMenu } from "@/coque/menu";
import {
  gesteDeLaFiche,
  gestesArticle,
  gestesClient,
  gestesCommande,
  gestesDeStock,
  type FicheLue,
  type Geste,
} from "@/coque/palette/gestes";
import {
  useArticles,
  useClients,
  useCommandes,
  useDerniersOuverts,
  type Trouves,
} from "@/coque/palette/recherche";
import { compter, MINIMUM_RECHERCHE } from "@/pages/referentiels/recherche";
import { cn } from "@/lib/utils";

// Palette de commandes (E-43) : Ctrl+K (⌘K sur Mac) ou le bouton « Rechercher »
// de la barre du haut. Aller à un écran du menu, ou trouver un article, un
// client, une commande et choisir son geste. Sans dépendance : la fenêtre de
// Radix et une liste en combobox ARIA, parcourue par ↑ ↓ Entrée, fermée par
// Échap. Fermée, elle ne monte rien et n'appelle rien. E-44 : vide, elle
// montre d'abord les derniers ouverts, relus au serveur.

/** Attente après la dernière frappe avant d'interroger le serveur. */
export const ATTENTE_FRAPPE = 250;

const MESSAGE_ECHEC =
  "La recherche ne répond pas. Vérifiez la connexion, puis retapez.";

/** Vrai sur un Mac, un iPhone ou un iPad : le raccourci s'y dit ⌘K. */
function surMac(): boolean {
  if (typeof navigator === "undefined") return false;
  return /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
}

/** Le texte sans casse ni accent, pour trouver un écran par son nom. */
function simplifier(texte: string): string {
  return texte.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

/** Une autre fenêtre est ouverte (tiroir du menu, confirmation) : Ctrl+K attend. */
function autreFenetreOuverte(): boolean {
  return (
    document.querySelector(
      '[role="dialog"][data-state="open"], [role="alertdialog"][data-state="open"]',
    ) !== null
  );
}

type ProprietesPalette = {
  /** Le menu déjà filtré par les droits, celui de la coque. */
  menu: GroupeMenu[];
  /** Droits de la session ; null hors de la garde (tout s'affiche). */
  droits: readonly string[] | null;
  superutilisateur?: boolean;
};

/** Le bouton « Rechercher » de la barre du haut, le raccourci et la fenêtre. */
export function Palette({ menu, droits, superutilisateur }: ProprietesPalette) {
  const [ouverte, setOuverte] = useState(false);
  const bouton = useRef<HTMLButtonElement>(null);
  // Ouverte au clavier, la palette rend le focus là où il était ; ouverte par
  // le bouton, au bouton ; un geste choisi le laisse au nouvel écran.
  const focusAvant = useRef<HTMLElement | null>(null);
  const gesteChoisi = useRef(false);
  const mac = surMac();

  useEffect(() => {
    const surTouche = (evenement: globalThis.KeyboardEvent) => {
      if (evenement.key.toLowerCase() !== "k") return;
      if (!(evenement.ctrlKey || evenement.metaKey)) return;
      if (evenement.altKey || evenement.shiftKey) return;
      if (ouverte) {
        evenement.preventDefault();
        return;
      }
      if (autreFenetreOuverte()) return;
      evenement.preventDefault();
      const actif = document.activeElement;
      focusAvant.current =
        actif instanceof HTMLElement && actif !== document.body ? actif : null;
      gesteChoisi.current = false;
      setOuverte(true);
    };
    window.addEventListener("keydown", surTouche);
    return () => window.removeEventListener("keydown", surTouche);
  }, [ouverte]);

  const ouvrirParLeBouton = () => {
    focusAvant.current = bouton.current;
    gesteChoisi.current = false;
    setOuverte(true);
  };

  return (
    <>
      <button
        ref={bouton}
        type="button"
        onClick={ouvrirParLeBouton}
        aria-haspopup="dialog"
        aria-keyshortcuts="Control+K Meta+K"
        className="inline-flex size-11 shrink-0 items-center justify-center gap-2 rounded-md border border-bleu-ciel text-blanc hover:bg-bleu-fonce focus-visible:outline-blanc sm:w-auto sm:px-3 lg:w-full lg:max-w-sm lg:justify-start lg:border-input lg:bg-fond lg:text-foreground lg:hover:bg-bleu-pale lg:focus-visible:outline-bleu"
      >
        <Icone nom="recherche" />
        <span className="max-sm:sr-only">Rechercher</span>
        <kbd
          aria-hidden="true"
          className="ml-auto hidden rounded border border-bleu-ciel px-1.5 font-sans text-sm sm:inline lg:border-input lg:bg-card lg:text-muted-foreground"
        >
          {mac ? "⌘ K" : "Ctrl K"}
        </kbd>
      </button>
      <Dialog open={ouverte} onOpenChange={setOuverte}>
        <DialogContent
          className="top-4 max-w-xl translate-y-0 gap-2 p-3 sm:top-[10dvh]"
          onCloseAutoFocus={(evenement) => {
            evenement.preventDefault();
            if (gesteChoisi.current) {
              // La coque porte le focus au nouvel écran ; si seul un
              // paramètre a changé, il va au contenu, sans défiler.
              document
                .getElementById("contenu")
                ?.focus({ preventScroll: true });
              return;
            }
            const cible = focusAvant.current;
            (cible?.isConnected ? cible : bouton.current)?.focus();
          }}
        >
          <Recherche
            menu={menu}
            droits={droits}
            superutilisateur={superutilisateur}
            choisir={() => {
              gesteChoisi.current = true;
              setOuverte(false);
            }}
          />
        </DialogContent>
      </Dialog>
    </>
  );
}

/** Une option de la liste : un écran ou un geste sur un résultat. */
type Option = { id: string; nom: string; chemin: string };

type Ligne = {
  cle: string;
  contenu: ReactNode;
  options: (Option & { texte: string })[];
};

type Section = {
  titre: string;
  lignes: Ligne[];
  /** « 5 sur 37 » quand le serveur en a plus que la page. */
  plus?: string;
  erreur?: boolean;
  /** Résultats de la section, pour le compte annoncé. */
  nombre: number;
  /** Une option par ligne, toute la ligne cliquable (écrans, derniers ouverts). */
  uneOption?: boolean;
};

function sectionTrouvee<T>(
  titre: string,
  requete: { data?: Trouves<T>; isError: boolean },
  ligne: (element: T) => Ligne,
): Section | null {
  if (requete.isError) return { titre, lignes: [], erreur: true, nombre: 0 };
  const trouves = requete.data;
  if (!trouves || trouves.elements.length === 0) return null;
  return {
    titre,
    lignes: trouves.elements.map(ligne),
    plus:
      trouves.total > trouves.elements.length
        ? `${trouves.elements.length} sur ${trouves.total.toLocaleString("fr-FR")}, précisez la recherche`
        : undefined,
    nombre: trouves.elements.length,
  };
}

function lignesDeGestes(prefixe: string, gestes: Geste[]) {
  return gestes.map((geste, rang) => ({
    id: `${prefixe}-${rang}`,
    nom: geste.nom,
    texte: geste.texte,
    chemin: geste.chemin,
  }));
}

function Recherche({
  menu,
  droits,
  superutilisateur,
  choisir,
}: ProprietesPalette & { choisir: () => void }) {
  const navigate = useNavigate();
  const ids = useId();
  const idListe = `${ids}-liste`;
  const [terme, setTerme] = useState("");
  const [envoye, setEnvoye] = useState("");
  // L'option active, par son identifiant : les derniers ouverts qui arrivent
  // après une flèche (E-44) ne la déplacent pas. Absente : la première.
  const [idActif, setIdActif] = useState<string | null>(null);

  // Le serveur est interrogé après une courte pause dans la frappe.
  useEffect(() => {
    const nettoye = terme.trim();
    const minuterie = window.setTimeout(
      () => setEnvoye(nettoye),
      ATTENTE_FRAPPE,
    );
    return () => window.clearTimeout(minuterie);
  }, [terme]);

  const articles = useArticles(envoye);
  const clients = useClients(envoye);
  const commandes = useCommandes(envoye);
  const derniers = useDerniersOuverts();

  // Les écrans : le menu permis, trouvé par son nom (sans casse ni accent).
  // Ce n'est pas une donnée du serveur ; la palette vide les montre tous.
  const cherche = simplifier(terme);
  const ecrans = menu
    .flatMap((groupe) => groupe.entrees)
    .filter((entree) => simplifier(entree.texte).includes(cherche));

  const sections: Section[] = [];
  // Les derniers ouverts, en tête de la palette vide seulement (E-44).
  if (!cherche && derniers.lues.length > 0) {
    sections.push({
      titre: "Derniers ouverts",
      nombre: derniers.lues.length,
      uneOption: true,
      lignes: derniers.lues.map((fiche) => {
        const geste = gesteDeLaFiche(fiche, droits);
        const cle = `dernier-${fiche.sorte}-${idDeLaFiche(fiche)}`;
        return {
          cle,
          contenu: <FicheDesDerniers fiche={fiche} geste={geste.texte} />,
          options: [{ id: `${ids}-${cle}`, ...geste }],
        };
      }),
    });
  }
  if (ecrans.length > 0) {
    sections.push({
      titre: "Écrans",
      nombre: ecrans.length,
      uneOption: true,
      lignes: ecrans.map((entree) => ({
        cle: `ecran-${entree.id}`,
        contenu: <EcranDuMenu icone={entree.icone} texte={entree.texte} />,
        options: [
          {
            id: `${ids}-ecran-${entree.id}`,
            nom: entree.texte,
            texte: entree.texte,
            chemin: entree.chemin,
          },
        ],
      })),
    });
  }
  const trouvees = [
    sectionTrouvee("Articles", articles, (article) => ({
      cle: `article-${article.id}`,
      contenu: (
        <>
          <span className="font-semibold">{article.code}</span> {article.nom}
        </>
      ),
      options: lignesDeGestes(`${ids}-article-${article.id}`, [
        ...gestesArticle(article),
        ...gestesDeStock(article, droits, superutilisateur),
      ]),
    })),
    sectionTrouvee("Clients", clients, (client) => ({
      cle: `client-${client.id}`,
      contenu: (
        <>
          <span className="font-semibold">{client.nom}</span>
          {client.quartier && (
            <span className="text-muted-foreground">, {client.quartier}</span>
          )}
        </>
      ),
      options: lignesDeGestes(
        `${ids}-client-${client.id}`,
        gestesClient(client, droits),
      ),
    })),
    sectionTrouvee("Commandes", commandes, (commande) => ({
      cle: `commande-${commande.id}`,
      contenu: (
        <>
          <span className="font-semibold">{commande.numero}</span>{" "}
          {commande.client_nom}
          <span className="text-muted-foreground">
            , {commande.magasin_nom}
          </span>
        </>
      ),
      options: lignesDeGestes(
        `${ids}-commande-${commande.id}`,
        gestesCommande(commande, droits),
      ),
    })),
  ];
  for (const section of trouvees) if (section) sections.push(section);

  // Seules comptent les recherches lancées pour le terme envoyé.
  const lancees = [
    envoye.length >= MINIMUM_RECHERCHE ? articles : null,
    envoye.length >= MINIMUM_RECHERCHE ? clients : null,
    /[0-9]/.test(envoye) ? commandes : null,
  ].filter((requete) => requete !== null);
  const enCours =
    terme.trim() !== envoye ||
    lancees.some((requete) => requete.isFetching) ||
    (!cherche && derniers.enCours);
  const enEchec = sections.some((section) => section.erreur);

  const options = sections.flatMap((section) =>
    section.lignes.flatMap((ligne) => ligne.options),
  );
  const rang = Math.max(
    options.findIndex((option) => option.id === idActif),
    0,
  );
  const active = options[rang];

  const aller = (option: Option) => {
    navigate(option.chemin);
    choisir();
  };

  const surTouche = (evenement: KeyboardEvent<HTMLInputElement>) => {
    if (options.length === 0) return;
    if (evenement.key === "ArrowDown") {
      evenement.preventDefault();
      setIdActif(options[(rang + 1) % options.length].id);
    } else if (evenement.key === "ArrowUp") {
      evenement.preventDefault();
      setIdActif(options[(rang - 1 + options.length) % options.length].id);
    } else if (evenement.key === "Enter" && active) {
      evenement.preventDefault();
      aller(active);
    }
  };

  // L'option active reste visible quand ↑ ↓ la font sortir du cadre.
  useEffect(() => {
    if (!active) return;
    document.getElementById(active.id)?.scrollIntoView?.({ block: "nearest" });
  }, [active]);

  const nombre = sections.reduce((somme, section) => somme + section.nombre, 0);
  const annonce = enCours
    ? "Recherche en cours."
    : nombre === 0
      ? "Aucun résultat."
      : `${compter(nombre, "résultat", "résultats")}.`;

  return (
    <div className="grid min-h-0 gap-2">
      <DialogTitle className="sr-only">Rechercher</DialogTitle>
      <DialogDescription className="sr-only">
        Un écran, un article, un client ou un numéro de commande. Flèches pour
        parcourir, Entrée pour ouvrir, Échap pour fermer.
      </DialogDescription>
      <div className="mr-12 flex items-center gap-2 rounded-md border border-input bg-card px-3 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-bleu">
        <Icone nom="recherche" className="text-muted-foreground" />
        <input
          role="combobox"
          aria-label="Rechercher"
          aria-expanded={options.length > 0}
          aria-controls={idListe}
          aria-autocomplete="list"
          aria-activedescendant={active?.id}
          autoComplete="off"
          spellCheck={false}
          value={terme}
          onChange={(evenement) => {
            setTerme(evenement.target.value);
            setIdActif(null);
          }}
          onKeyDown={surTouche}
          placeholder="Écran, article, client, n° de commande"
          className="min-h-11 w-full min-w-0 bg-transparent py-2 text-base text-foreground outline-none placeholder:text-muted-foreground"
        />
      </div>
      <p role="status" className="sr-only">
        {annonce}
      </p>
      <div
        id={idListe}
        role="listbox"
        aria-label="Résultats"
        className="max-h-[min(28rem,calc(100dvh-9rem))] overflow-y-auto"
      >
        {sections.map((section) => (
          <SectionDeResultats
            key={section.titre}
            section={section}
            idActive={active?.id}
            survoler={setIdActif}
            aller={aller}
          />
        ))}
      </div>
      {!enCours && !enEchec && nombre === 0 && cherche && (
        <p className="px-2 py-1 text-muted-foreground">
          Aucun résultat pour « {terme.trim()} ».
        </p>
      )}
    </div>
  );
}

function idDeLaFiche(fiche: FicheLue): number {
  if (fiche.sorte === "article") return fiche.article.id;
  if (fiche.sorte === "client") return fiche.client.id;
  return fiche.commande.id;
}

/** Une fiche des derniers ouverts : comme dans la recherche, et son geste à droite. */
function FicheDesDerniers({
  fiche,
  geste,
}: {
  fiche: FicheLue;
  geste: string;
}) {
  let texte: ReactNode;
  if (fiche.sorte === "article") {
    texte = (
      <>
        <span className="font-semibold">{fiche.article.code}</span>{" "}
        {fiche.article.nom}
      </>
    );
  } else if (fiche.sorte === "client") {
    texte = (
      <>
        <span className="font-semibold">{fiche.client.nom}</span>
        {fiche.client.quartier && <>, {fiche.client.quartier}</>}
      </>
    );
  } else {
    texte = (
      <>
        <span className="font-semibold">{fiche.commande.numero}</span>{" "}
        {fiche.commande.client_nom}, {fiche.commande.magasin_nom}
      </>
    );
  }
  return (
    <span className="flex w-full min-w-0 items-center gap-3">
      <span className="min-w-0 flex-1 break-words">{texte}</span>
      <span className="shrink-0 text-sm">{geste}</span>
    </span>
  );
}

function EcranDuMenu({ icone, texte }: { icone: NomIcone; texte: string }) {
  return (
    <span className="flex items-center gap-3">
      <Icone nom={icone} />
      {texte}
    </span>
  );
}

function SectionDeResultats({
  section,
  idActive,
  survoler,
  aller,
}: {
  section: Section;
  idActive?: string;
  survoler: (id: string) => void;
  aller: (option: Option) => void;
}) {
  const idTitre = useId();
  const uneOption = section.uneOption === true;
  return (
    <div role="group" aria-labelledby={idTitre} className="py-1">
      <p
        id={idTitre}
        className="flex flex-wrap items-baseline justify-between gap-x-2 px-2 pt-1 text-sm font-semibold text-muted-foreground"
      >
        {section.titre}
        {section.plus && <span className="font-normal">{section.plus}</span>}
      </p>
      {section.erreur && (
        <p role="alert" className="px-2 py-1 text-sm text-refus">
          {MESSAGE_ECHEC}
        </p>
      )}
      {section.lignes.map((ligne) =>
        uneOption ? (
          ligne.options.map((option) => (
            <div
              key={option.id}
              id={option.id}
              role="option"
              aria-selected={option.id === idActive}
              aria-label={option.nom}
              onMouseDown={(evenement) => evenement.preventDefault()}
              onMouseMove={() => survoler(option.id)}
              onClick={() => aller(option)}
              className={cn(
                "flex min-h-11 cursor-pointer items-center rounded-md px-2",
                option.id === idActive && "bg-bleu text-blanc",
              )}
            >
              {ligne.contenu}
            </div>
          ))
        ) : (
          <div
            key={ligne.cle}
            role="presentation"
            className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-1"
          >
            <span aria-hidden="true" className="min-w-0 flex-1 basis-40">
              {ligne.contenu}
            </span>
            <span role="presentation" className="flex flex-wrap gap-1">
              {ligne.options.map((option) => (
                <span
                  key={option.id}
                  id={option.id}
                  role="option"
                  aria-selected={option.id === idActive}
                  aria-label={option.nom}
                  onMouseDown={(evenement) => evenement.preventDefault()}
                  onMouseMove={() => survoler(option.id)}
                  onClick={() => aller(option)}
                  className={cn(
                    "inline-flex min-h-11 cursor-pointer items-center rounded-md border border-input px-3 text-sm font-semibold",
                    option.id === idActive && "border-bleu bg-bleu text-blanc",
                  )}
                >
                  {option.texte}
                </span>
              ))}
            </span>
          </div>
        ),
      )}
    </div>
  );
}
