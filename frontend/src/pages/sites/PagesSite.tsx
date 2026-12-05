import { useLocation, useNavigate, useParams } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { useSession } from "@/coque/moi";
import { Page } from "@/coque/Page";
import {
  ARCHIVAGE_A_L_ECRAN,
  DialogueArchivage,
} from "@/pages/referentiels/DialogueArchivage";
import { exiger } from "@/pages/referentiels/erreurs";
import { MessageDeRetour } from "@/pages/referentiels/Formulaire";
import {
  NATURES,
  reglageEnMots,
  useRafraichirSites,
  useSites,
  type Site,
} from "@/pages/sites/donnees";
import {
  ModifierSiteFormulaire,
  NouveauSiteFormulaire,
} from "@/pages/sites/FormulaireSite";
import { entierPositif } from "@/stock/donnees";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Sites", chemin: "/sites" },
];

function ErreurDeLecture({ message }: { message: string }) {
  return (
    <Alert variant="refus">
      <AlertTitle>Les sites n'ont pas pu être lus.</AlertTitle>
      <p>{message}</p>
    </Alert>
  );
}

/**
 * Nouveau site (E-13) ; une fois enregistré, retour à la liste. Un magasin
 * est créé avec son premier entrepôt (ADR 0023) : les deux sont annoncés.
 */
export function NouveauSite() {
  const naviguer = useNavigate();
  const { data, error } = useSites();
  const magasins = (data ?? []).filter(
    (site) => site.nature === "magasin" && !site.archive,
  );
  return (
    <Page
      titre="Nouveau site"
      sousTitre="Un magasin, ou un entrepôt rattaché à un magasin"
      fil={FIL}
    >
      {error && <ErreurDeLecture message={error.message} />}
      <NouveauSiteFormulaire
        magasins={magasins}
        onEnregistre={(site) =>
          naviguer("/sites", {
            state: {
              succes: {
                titre: `Site ${site.nom} enregistré, code ${site.code}.`,
                ...(site.depot
                  ? {
                      detail: `Son premier entrepôt, ${site.depot.nom}, est enregistré aussi, code ${site.depot.code}.`,
                    }
                  : {}),
              },
            },
          })
        }
      />
    </Page>
  );
}

/**
 * Fiche d'un site lu (E-13) : code, nature et magasin en texte ; le nom. Le
 * réglage d'un magasin (E-28, ADR 0023) se lit en mots ; seul le
 * superutilisateur, tel que `/api/moi` le dit, le voit en écriture : l'écran
 * masque, le serveur juge (403). L'archivage est caché tant
 * qu'`ARCHIVAGE_A_L_ECRAN` est à faux (E-37).
 */
export function FicheSiteContenu({
  site,
  magasin,
}: {
  site: Site;
  magasin: Site | undefined;
}) {
  const naviguer = useNavigate();
  const ici = useLocation();
  const rafraichir = useRafraichirSites();
  const superutilisateur = useSession()?.moi.superutilisateur ?? false;
  const nature = NATURES[site.nature];
  const reglage = reglageEnMots(site);

  return (
    <Page titre={site.nom} sousTitre={nature} fil={FIL}>
      <MessageDeRetour />
      {site.archive && (
        <Alert>
          <p>
            Ce site est archivé : on n'y saisit plus rien. Son historique et ses
            rapports restent.
          </p>
        </Alert>
      )}
      <dl className="grid max-w-xl grid-cols-[auto_1fr] gap-x-4 gap-y-2">
        <dt className="text-muted-foreground">Code</dt>
        <dd className="font-semibold">{site.code}</dd>
        <dt className="text-muted-foreground">Nature</dt>
        <dd className="font-semibold">{nature}</dd>
        {site.nature === "depot" && (
          <>
            <dt className="text-muted-foreground">Magasin</dt>
            <dd className="font-semibold">
              {magasin ? `${magasin.nom} (${magasin.code})` : "Non lu"}
            </dd>
          </>
        )}
        {reglage && (
          <>
            <dt className="text-muted-foreground">Stock propre</dt>
            <dd className="font-semibold">{reglage}</dd>
          </>
        )}
      </dl>
      <p className="max-w-xl text-muted-foreground">
        Le code, la nature et le magasin de rattachement ne se modifient pas.
      </p>
      <ModifierSiteFormulaire
        key={`${site.id}-${site.nom}-${site.vend_son_stock}`}
        site={site}
        reglageModifiable={superutilisateur && site.nature === "magasin"}
        onEnregistre={(enregistre) =>
          naviguer(ici, {
            replace: true,
            state: {
              succes: { titre: `Site ${enregistre.nom} enregistré.` },
            },
          })
        }
      />
      {ARCHIVAGE_A_L_ECRAN && !site.archive && (
        <DialogueArchivage
          nom={site.nom}
          ouvrir="Archiver ce site…"
          explication="On n'y saisira plus rien. Son historique et ses rapports restent. Le serveur refuse s'il reste du stock, du transit ou une commande non soldée."
          garder="Garder le site"
          confirmer="Archiver le site"
          archiver={() =>
            exiger(
              api.PATCH("/api/sites/{site_id}", {
                params: { path: { site_id: site.id } },
                body: { archive: true },
              }),
            )
          }
          onArchive={async () => {
            await rafraichir();
            naviguer("/sites", {
              state: {
                succes: {
                  titre: `Site ${site.nom} archivé.`,
                  detail:
                    "On n'y saisit plus rien ; il reste dans les rapports.",
                },
              },
            });
          }}
        />
      )}
    </Page>
  );
}

/**
 * Route `/sites/:id` (E-13) : le site est pris dans `GET /api/sites` (pas de
 * route d'un seul site), archivé compris.
 */
export function FicheSite() {
  const id = entierPositif(useParams().id);
  const { data, error } = useSites();
  const site = data?.find((s) => s.id === id);
  if (site) {
    const magasin = data?.find((s) => s.id === site.magasin);
    return <FicheSiteContenu site={site} magasin={magasin} />;
  }
  const introuvable = id === null || data !== undefined;
  return (
    <Page titre={introuvable ? "Site inconnu" : "Fiche"} fil={FIL}>
      {introuvable ? (
        <Alert variant="attention">
          <AlertTitle>Site inconnu.</AlertTitle>
          <p>Cette adresse ne mène à aucun site. Cherchez-le dans la liste.</p>
        </Alert>
      ) : error ? (
        <ErreurDeLecture message={error.message} />
      ) : (
        <p role="status">Lecture de la fiche…</p>
      )}
    </Page>
  );
}
