import { useEffect, useRef, useState, type MouseEvent } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { Icone } from "@/components/Icone";
import { Marque } from "@/components/Marque";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { MENU, type GroupeMenu } from "@/coque/menu";

export type Utilisateur = { nom: string; fonction: string };

type ProprietesCoque = {
  /** Personne connectée ; E-1b la donne depuis /api/moi (T228). */
  utilisateur?: Utilisateur;
  /** Nom du site courant. */
  site?: string;
  /** Menu déjà filtré par les droits ; tout le menu par défaut. */
  menu?: GroupeMenu[];
};

/**
 * Coque de l'application (E-1), à l'allure des maquettes : lien d'évitement,
 * en-tête, menu en barre latérale à partir de 1024 px et en tiroir en dessous
 * (T226), contenu. Aucune règle métier, aucun appel à l'API.
 */
export function Coque({ utilisateur, site, menu = MENU }: ProprietesCoque) {
  const [tiroirOuvert, setTiroirOuvert] = useState(false);
  const contenu = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const cheminPrecedent = useRef(pathname);
  // Où va le focus quand le tiroir se ferme : au bouton du menu (Échap,
  // « Fermer »), en haut du nouvel écran (un écran choisi), ou au contenu sans
  // défiler (la fenêtre élargie au-delà de 1024 px a masqué le bouton).
  const focusApresTiroir = useRef<"bouton" | "haut" | "contenu">("bouton");

  // Le nouvel écran s'affiche depuis le haut, en-tête compris ; le focus va
  // au contenu sans faire défiler la page sous l'en-tête.
  const allerEnHaut = () => {
    window.scrollTo(0, 0);
    contenu.current?.focus({ preventScroll: true });
  };

  // Après un changement d'écran, le focus va au contenu : le clavier et le
  // lecteur d'écran repartent du nouvel écran, pas du lien cliqué.
  // (Comparé au chemin précédent, pas au premier rendu : le mode strict de
  // React lance deux fois l'effet au montage.)
  useEffect(() => {
    if (cheminPrecedent.current === pathname) return;
    cheminPrecedent.current = pathname;
    allerEnHaut();
  }, [pathname]);

  // Tablette qui tourne ou fenêtre élargie : à partir de 1024 px, la barre
  // latérale remplace le tiroir, qui se ferme (T233).
  useEffect(() => {
    const large = window.matchMedia?.("(min-width: 64rem)");
    if (!large) return;
    const surChangement = () => {
      if (!large.matches) return;
      focusApresTiroir.current = "contenu";
      setTiroirOuvert(false);
    };
    large.addEventListener("change", surChangement);
    return () => large.removeEventListener("change", surChangement);
  }, []);

  const choisirDansLeTiroir = () => {
    focusApresTiroir.current = "haut";
    setTiroirOuvert(false);
  };

  const allerAuContenu = (evenement: MouseEvent<HTMLAnchorElement>) => {
    evenement.preventDefault();
    contenu.current?.focus();
  };

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_minmax(0,1fr)] lg:grid-rows-[auto_1fr]">
      {/* Le contour du focus se dessine dans le lien, sur son fond de carte
          (3:1), et non sur l'en-tête bleu nuit qu'il recouvre (1,78:1). */}
      <a
        href="#contenu"
        onClick={allerAuContenu}
        className="absolute -top-16 left-2 z-50 rounded-md bg-card px-4 py-2.5 font-semibold text-bleu focus:top-2 focus-visible:-outline-offset-4"
      >
        Aller au contenu
      </a>

      <header
        className={`entete flex items-center gap-2 bg-bleu-nuit px-3 py-2 text-blanc lg:col-start-2 lg:border-b lg:bg-card lg:px-6 lg:text-foreground pas-a-l-impression ${site || utilisateur ? "" : "lg:hidden"}`}
      >
        <Sheet open={tiroirOuvert} onOpenChange={setTiroirOuvert}>
          <SheetTrigger className="inline-flex size-11 shrink-0 items-center justify-center rounded-md border border-bleu-ciel lg:hidden">
            <Icone nom="menu" />
            <span className="sr-only">Menu</span>
          </SheetTrigger>
          <SheetContent
            aria-describedby={undefined}
            onCloseAutoFocus={(evenement) => {
              const cible = focusApresTiroir.current;
              focusApresTiroir.current = "bouton";
              if (cible === "bouton") return;
              evenement.preventDefault();
              if (cible === "haut") allerEnHaut();
              else contenu.current?.focus({ preventScroll: true });
            }}
            className="sur-sombre bg-bleu-nuit p-3 text-blanc"
          >
            <SheetTitle className="sr-only">Menu</SheetTitle>
            <div className="mb-2 flex items-center justify-between">
              <LienMarque surSombre onClick={choisirDansLeTiroir} />
              <SheetClose className="inline-grid size-11 place-items-center rounded-md border border-bleu-ciel">
                <Icone nom="fermer" />
                <span className="sr-only">Fermer le menu</span>
              </SheetClose>
            </div>
            <Menu menu={menu} onChoix={choisirDansLeTiroir} />
            {utilisateur && (
              <div className="mt-auto border-t border-bleu px-3 pt-4 pb-1">
                <p className="font-bold">{utilisateur.nom}</p>
                <p className="text-sm text-bleu-ciel">{utilisateur.fonction}</p>
              </div>
            )}
          </SheetContent>
        </Sheet>

        <div className="lg:hidden">
          <LienMarque surSombre texteRepliable />
        </div>

        {site && (
          <p className="ml-auto flex min-h-11 min-w-0 items-center gap-2 font-semibold lg:ml-0">
            <Icone nom="site" />
            <span className="truncate">
              <span className="sr-only">Site courant : </span>
              {site}
            </span>
          </p>
        )}

        {utilisateur && (
          <p className="ml-auto hidden text-right leading-tight lg:block">
            <strong>{utilisateur.nom}</strong>
            <br />
            <span className="text-sm text-muted-foreground">
              {utilisateur.fonction}
            </span>
          </p>
        )}
      </header>

      <aside className="sur-sombre sticky top-0 hidden h-dvh flex-col overflow-y-auto bg-bleu-nuit p-3 text-blanc lg:col-start-1 lg:row-span-2 lg:row-start-1 lg:flex pas-a-l-impression">
        <div className="mb-2">
          <LienMarque surSombre />
        </div>
        <Menu menu={menu} />
      </aside>

      <main
        id="contenu"
        ref={contenu}
        tabIndex={-1}
        className="min-w-0 space-y-5 p-4 outline-none lg:col-start-2 lg:max-w-[76rem] lg:p-6"
      >
        <Outlet />
      </main>
    </div>
  );
}

// Sous 480 px, l'en-tête ne garde que le logo : la place va au site courant.
function LienMarque({
  surSombre = false,
  texteRepliable = false,
  onClick,
}: {
  surSombre?: boolean;
  texteRepliable?: boolean;
  onClick?: () => void;
}) {
  return (
    <Link
      to="/"
      onClick={onClick}
      className={`inline-flex min-h-11 items-center gap-2 font-bold no-underline ${surSombre ? "text-blanc" : "text-foreground"}`}
    >
      <Marque />
      <span className={texteRepliable ? "max-[30rem]:sr-only" : undefined}>
        Bayala Stock
      </span>
      <span className="sr-only">, accueil</span>
    </Link>
  );
}

function Menu({ menu, onChoix }: { menu: GroupeMenu[]; onChoix?: () => void }) {
  return (
    <nav aria-label="Menu principal">
      {menu.map((groupe) => (
        <div key={groupe.titre ?? "accueil"}>
          {groupe.titre && (
            <p className="mt-4 mb-1 px-3 text-sm font-semibold text-bleu-ciel">
              {groupe.titre}
            </p>
          )}
          <ul>
            {groupe.entrees.map((entree) => (
              <li key={entree.id}>
                <NavLink
                  to={entree.chemin}
                  end
                  onClick={onChoix}
                  className="flex min-h-11 items-center gap-3 rounded-md border-l-4 border-transparent px-3 py-1.5 text-blanc no-underline hover:bg-bleu-fonce aria-[current=page]:border-ocre aria-[current=page]:bg-bleu aria-[current=page]:font-bold"
                >
                  <Icone nom={entree.icone} />
                  {entree.texte}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}
