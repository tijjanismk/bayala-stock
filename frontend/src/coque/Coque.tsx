import { useEffect, useId, useRef, useState, type MouseEvent } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { Icone } from "@/components/Icone";
import { Marque } from "@/components/Marque";
import { Notifications } from "@/components/Notifications";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { MENU, menuPermis, type GroupeMenu } from "@/coque/menu";
import { useSession, type SessionOuverte } from "@/coque/moi";
import { Palette } from "@/coque/palette/Palette";
import { cn } from "@/lib/utils";

// Le menu replié est une préférence du poste (E-38) : elle tient d'un écran à
// l'autre et après un rechargement. Sans stockage (navigation privée), le menu
// s'affiche déplié.
const CLE_MENU_REPLIE = "bayala.menu-replie";

function lireMenuReplie(): boolean {
  try {
    return window.localStorage.getItem(CLE_MENU_REPLIE) === "oui";
  } catch {
    return false;
  }
}

function ecrireMenuReplie(replie: boolean) {
  try {
    if (replie) window.localStorage.setItem(CLE_MENU_REPLIE, "oui");
    else window.localStorage.removeItem(CLE_MENU_REPLIE);
  } catch {
    // Le choix vaut alors pour cet écran seulement.
  }
}

/** Personne connectée : son nom, et dessous son identifiant (T266). */
export type Utilisateur = { nom: string; detail: string };

type ProprietesCoque = {
  /** Personne connectée ; par défaut celle de la session (/api/moi). */
  utilisateur?: Utilisateur;
  /** Nom du site courant ; par défaut celui de la session (T267). */
  site?: string;
  /** Menu déjà filtré ; par défaut celui des droits de la session (T268),
   * tout le menu hors de la garde de session (T265). */
  menu?: GroupeMenu[];
};

/**
 * Coque de l'application (E-1), à l'allure des maquettes : lien d'évitement,
 * en-tête, menu en barre latérale à partir de 1024 px et en tiroir en dessous
 * (T226), contenu. Aucune règle métier ; l'utilisateur, le site et le menu
 * viennent de la garde de session (E-1b), la coque n'appelle pas l'API.
 */
export function Coque(proprietes: ProprietesCoque) {
  const session = useSession();
  const utilisateur =
    proprietes.utilisateur ??
    (session
      ? { nom: session.moi.nom, detail: session.moi.identifiant }
      : undefined);
  const site = proprietes.site ?? session?.site?.nom;
  const menu =
    proprietes.menu ??
    (session
      ? menuPermis(session.moi.droits, session.moi.superutilisateur)
      : MENU);
  const [tiroirOuvert, setTiroirOuvert] = useState(false);
  // À partir de 1024 px, la barre latérale se replie sur ses icônes (E-38).
  const [replie, setReplie] = useState(lireMenuReplie);
  const basculerLeMenu = () => {
    ecrireMenuReplie(!replie);
    setReplie(!replie);
  };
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
    <div
      // La barre de validation collée lit cet attribut pour suivre le menu.
      data-menu={replie ? "replie" : "deplie"}
      className={cn(
        "min-h-dvh lg:grid lg:grid-rows-[auto_1fr]",
        replie
          ? "lg:grid-cols-[4.5rem_minmax(0,1fr)]"
          : "lg:grid-cols-[16rem_minmax(0,1fr)]",
      )}
    >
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
        className={`entete flex items-center gap-2 bg-bleu-nuit px-3 py-2 text-blanc lg:col-start-2 lg:border-b lg:bg-card lg:px-5 lg:text-foreground pas-a-l-impression ${site || utilisateur ? "" : "lg:hidden"}`}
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
              <Compte
                utilisateur={utilisateur}
                administrateur={session?.moi.administration}
                deconnecter={session?.deconnecter}
              />
            )}
          </SheetContent>
        </Sheet>

        <div className="lg:hidden">
          <LienMarque surSombre texteRepliable />
        </div>

        {/* La palette de commandes (E-43) : au milieu de la barre du haut. */}
        <div className="flex min-w-0 flex-1 justify-center">
          <Palette
            menu={menu}
            droits={session?.moi.droits ?? null}
            superutilisateur={session?.moi.superutilisateur}
          />
        </div>

        {site && <MagasinDeTravail nom={site} session={session} />}

        {utilisateur && (
          <div className="ml-auto hidden items-center gap-3 lg:flex">
            <Pastille nom={utilisateur.nom} />
            <p className="leading-tight">
              <strong>{utilisateur.nom}</strong>
              <br />
              <span className="text-sm text-muted-foreground">
                {utilisateur.detail}
              </span>
            </p>
          </div>
        )}
      </header>

      <aside
        id="barre-laterale"
        // Fenêtre basse : le menu défile dans la barre. Sa barre de défilement
        // est fine et aux couleurs du menu, pour ne pas décentrer les icônes.
        className={cn(
          "sur-sombre sticky top-0 hidden h-dvh flex-col overflow-x-hidden overflow-y-auto bg-bleu-nuit py-3 text-blanc [scrollbar-color:var(--bleu)_transparent] [scrollbar-width:thin] lg:col-start-1 lg:row-span-2 lg:row-start-1 lg:flex pas-a-l-impression",
          replie ? "px-2" : "px-3",
        )}
      >
        <div
          className={cn(
            "mb-2 flex items-center gap-1",
            replie ? "flex-col" : "justify-between",
          )}
        >
          <LienMarque surSombre sansTexte={replie} />
          <button
            type="button"
            onClick={basculerLeMenu}
            aria-expanded={!replie}
            aria-controls="barre-laterale"
            title={replie ? "Déplier le menu" : "Replier le menu"}
            className="inline-grid size-11 shrink-0 place-items-center rounded-md text-blanc hover:bg-bleu-fonce"
          >
            <Icone nom="menu" />
            <span className="sr-only">
              {replie ? "Déplier le menu" : "Replier le menu"}
            </span>
          </button>
        </div>
        <Menu menu={menu} replie={replie} />
        {utilisateur && (
          <Compte
            utilisateur={utilisateur}
            administrateur={session?.moi.administration}
            deconnecter={session?.deconnecter}
            replie={replie}
          />
        )}
      </aside>

      <main
        id="contenu"
        ref={contenu}
        tabIndex={-1}
        className="min-w-0 space-y-4 p-3 outline-none lg:col-start-2 lg:p-5"
      >
        <Notifications>
          <Outlet />
        </Notifications>
      </main>
    </div>
  );
}

function MagasinDeTravail({
  nom,
  session,
}: {
  nom: string;
  session: SessionOuverte | null;
}) {
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const magasins = session?.moi.magasins_autorises;
  const changer = session?.changerMagasin;
  const courant = session?.moi.magasin_courant;

  return (
    <div className="ml-auto flex min-h-11 min-w-0 flex-col justify-center gap-1 font-semibold lg:order-first lg:ml-0">
      {changer && courant && magasins && magasins.length > 1 ? (
        <>
          <select
            aria-label="Magasin courant"
            className="min-h-11 max-w-[44vw] truncate rounded-md border border-current bg-bleu-nuit px-2 text-blanc lg:max-w-64 lg:border-input lg:bg-card lg:text-foreground"
            value={courant}
            disabled={envoi}
            onChange={async (evenement) => {
              setEnvoi(true);
              setErreur(null);
              setErreur(await changer(Number(evenement.target.value)));
              setEnvoi(false);
            }}
          >
            {magasins.map((magasin) => (
              <option key={magasin.id} value={magasin.id}>
                {magasin.nom}
              </option>
            ))}
          </select>
          {erreur && (
            <p role="alert" className="max-w-64 text-sm">
              {erreur}
            </p>
          )}
        </>
      ) : (
        <p className="flex min-w-0 items-center gap-2">
          <Icone nom="site" />
          <span className="truncate">
            <span className="sr-only">
              {courant ? "Magasin courant : " : "Site courant : "}
            </span>
            {nom}
          </span>
        </p>
      )}
    </div>
  );
}

// Bas du menu, comme les maquettes : la personne et « Se déconnecter ».
function Compte({
  utilisateur,
  administrateur = false,
  deconnecter,
  replie = false,
}: {
  utilisateur: Utilisateur;
  administrateur?: boolean;
  deconnecter?: () => Promise<string | null>;
  /** Barre repliée : l'icône seule, le nom reste pour le lecteur d'écran. */
  replie?: boolean;
}) {
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const surClic = async () => {
    if (!deconnecter || envoi) return;
    setEnvoi(true);
    setErreur(null);
    const message = await deconnecter();
    // Réussie, la déconnexion a quitté la coque : plus rien à mettre à jour.
    if (message) {
      setErreur(message);
      setEnvoi(false);
    }
  };

  return (
    <div className={cn("mt-auto border-t border-bleu pt-3 pb-1")}>
      <div
        className={cn(
          "flex items-center gap-3",
          replie ? "justify-center" : "px-1",
        )}
      >
        <Pastille nom={utilisateur.nom} />
        <div className={cn("min-w-0 leading-tight", replie && "sr-only")}>
          <p className="font-bold [overflow-wrap:anywhere]">
            {utilisateur.nom}
          </p>
          <p className="text-sm text-bleu-ciel [overflow-wrap:anywhere]">
            {utilisateur.detail}
          </p>
        </div>
      </div>
      {administrateur && (
        <a
          href="/admin/"
          title={replie ? "Administration" : undefined}
          className={cn(
            "mt-3 flex min-h-11 items-center justify-center gap-2 rounded-md border border-bleu-ciel font-semibold text-blanc no-underline hover:bg-bleu-fonce",
            replie ? "mx-auto size-11" : "w-full px-3 py-1.5",
          )}
        >
          <Icone nom="reglages" />
          <span className={cn(replie && "sr-only")}>Administration</span>
        </a>
      )}
      {deconnecter && (
        <button
          type="button"
          onClick={surClic}
          disabled={envoi}
          title={replie ? "Se déconnecter" : undefined}
          className={cn(
            "mt-3 flex min-h-11 items-center justify-center gap-2 rounded-md border border-bleu-ciel font-semibold text-blanc hover:bg-bleu-fonce disabled:opacity-60",
            replie ? "mx-auto size-11" : "w-full px-3 py-1.5",
          )}
        >
          <Icone nom="sortir" />
          <span className={cn(replie && "sr-only")}>
            {envoi ? "Déconnexion…" : "Se déconnecter"}
          </span>
        </button>
      )}
      {erreur && (
        <p
          role="alert"
          className="mt-2 rounded-md bg-card p-2 text-sm text-refus"
        >
          {erreur}
        </p>
      )}
    </div>
  );
}

// L'initiale de la personne dans un rond (E-40) : elle tient le bloc du compte
// et reste visible quand la barre repliée cache le nom. Décorative : le nom
// est écrit à côté, ou gardé pour le lecteur d'écran.
function Pastille({ nom }: { nom: string }) {
  return (
    <span
      aria-hidden="true"
      className="grid size-10 shrink-0 place-items-center rounded-full bg-bleu font-bold text-blanc"
    >
      {nom.trim().charAt(0).toUpperCase()}
    </span>
  );
}

// Sous 480 px, l'en-tête ne garde que le logo : la place va au site courant.
function LienMarque({
  surSombre = false,
  texteRepliable = false,
  sansTexte = false,
  onClick,
}: {
  surSombre?: boolean;
  texteRepliable?: boolean;
  /** Barre repliée : le logo seul, le nom reste pour le lecteur d'écran. */
  sansTexte?: boolean;
  onClick?: () => void;
}) {
  return (
    <Link
      to="/"
      onClick={onClick}
      className={`inline-flex min-h-11 items-center gap-2 font-bold no-underline ${surSombre ? "text-blanc" : "text-foreground"}`}
    >
      <Marque />
      <span
        className={cn(
          texteRepliable && "max-[30rem]:sr-only",
          sansTexte && "sr-only",
        )}
      >
        Bayala Stock
      </span>
      <span className="sr-only">, accueil</span>
    </Link>
  );
}

function Menu({
  menu,
  onChoix,
  replie = false,
}: {
  menu: GroupeMenu[];
  onChoix?: () => void;
  /** Barre repliée : les icônes seules ; chaque lien garde son nom (bulle au
   * survol, lecteur d'écran) et un filet tient lieu de titre de groupe. */
  replie?: boolean;
}) {
  const { pathname } = useLocation();
  const idListes = useId();
  // Groupe pliable (« Paramètres », E-40) : plié au départ. Tant qu'on n'a pas
  // cliqué son titre, il s'ouvre seul sur l'un de ses écrans ; le clic prime
  // ensuite, jusqu'au rechargement.
  const [choix, setChoix] = useState<Record<string, boolean>>({});
  return (
    <nav aria-label="Menu principal">
      {menu.map((groupe, rang) => {
        const titre = groupe.titre;
        const pliable = Boolean(groupe.pliable && titre);
        const surUnDeSesEcrans = groupe.entrees.some(
          (entree) =>
            pathname === entree.chemin ||
            pathname.startsWith(`${entree.chemin}/`),
        );
        const ouvert = !pliable || (choix[titre ?? ""] ?? surUnDeSesEcrans);
        const idListe = `${idListes}-${rang}`;
        return (
          <div key={titre ?? "accueil"}>
            {titre && !pliable && (
              <p
                className={cn(
                  "mt-4 mb-1 px-3 text-sm font-semibold text-bleu-ciel",
                  replie && "sr-only",
                )}
              >
                {titre}
              </p>
            )}
            {titre && pliable && (
              <p
                className={cn(
                  replie ? "mt-2 border-t border-bleu pt-2" : "mt-3",
                )}
              >
                <button
                  type="button"
                  aria-expanded={ouvert}
                  aria-controls={idListe}
                  title={replie ? titre : undefined}
                  onClick={() =>
                    setChoix((avant) => ({ ...avant, [titre]: !ouvert }))
                  }
                  className={cn(
                    "flex min-h-11 w-full items-center gap-3 rounded-md text-sm font-semibold text-bleu-ciel hover:bg-bleu-fonce",
                    replie ? "justify-center" : "justify-between px-3",
                  )}
                >
                  {replie && <Icone nom="reglages" />}
                  <span className={cn(replie && "sr-only")}>{titre}</span>
                  {!replie && (
                    <Icone
                      nom="chevron"
                      className={cn("size-5", ouvert && "rotate-180")}
                    />
                  )}
                </button>
              </p>
            )}
            <ul
              id={pliable ? idListe : undefined}
              hidden={!ouvert}
              className={cn(
                replie && titre && !pliable && "mt-2 border-t border-bleu pt-2",
              )}
            >
              {groupe.entrees.map((entree) => (
                <li key={entree.id}>
                  <NavLink
                    to={entree.chemin}
                    end
                    onClick={onChoix}
                    title={replie ? entree.texte : undefined}
                    className={cn(
                      "flex min-h-11 items-center gap-3 rounded-md border-l-4 border-transparent py-1.5 text-blanc no-underline hover:bg-bleu-fonce aria-[current=page]:border-ocre aria-[current=page]:bg-bleu aria-[current=page]:font-bold",
                      replie ? "justify-center pr-1" : "px-3",
                    )}
                  >
                    <Icone nom={entree.icone} />
                    <span className={cn(replie && "sr-only")}>
                      {entree.texte}
                    </span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </nav>
  );
}
