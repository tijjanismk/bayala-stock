import { ImprimerPdf } from "@/components/ImprimerPdf";
import { Link, useLocation, useParams } from "react-router";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import { ReferenceDeLaCommande } from "@/pages/commandes/ReferenceDeLaCommande";
import {
  nomDeLaCommande,
  nomDuSiteDeLaLigne,
  nombreDArticles,
  useCommande,
  type Commande,
  articles,
} from "@/pages/commandes/commandes";
import {
  cheminLivraison,
  estVide,
  peutLivrer,
  useDroits,
} from "@/pages/commandes/livraison";
import { cheminRetours, peutRetourner } from "@/pages/commandes/retour";
import { avecUnite } from "@/pages/saisie";
import { AnnulationsDeLaCommande } from "@/stock/AnnulationsDeLaCommande";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";
import { negatifsRecus } from "@/stock/negatif";
import { AvertissementStockNegatif } from "@/stock/StockNegatif";
import { nomAvecNature } from "@/lib/sites";
import { useRetenirOuverte } from "@/coque/palette/derniers";

const FIL = [{ texte: "Accueil", chemin: "/" }];

/** L'état de la commande en mots (règle 7), lu des dates posées par le serveur. */
function etat(commande: Commande): { titre: string; texte: string } {
  if (commande.soldee_le) {
    return { titre: "Soldée", texte: "Plus rien n'est à livrer." };
  }
  if (commande.figee_le) {
    return {
      titre: "En cours de livraison",
      texte:
        "Elle a une livraison ou une annulation : elle ne se modifie plus. Un besoin en plus passe par une nouvelle commande.",
    };
  }
  return {
    titre: "Rien n'est encore livré",
    texte: "Elle se modifie tant que c'est le cas.",
  };
}

/**
 * Fiche d'une commande (E-3) : client, magasin, date, et par ligne le
 * commandé, le livré et le reste à livrer calculés par le serveur. Dans la
 * barre du bas, « Livrer cette commande » (E-4, bouton principal) mène à la
 * livraison et à l'annulation du non-livré ; « Enregistrer un retour » (E-5,
 * secondaire) mène aux livraisons de la commande.
 */
export function FicheCommande() {
  const { commandeId } = useParams();
  const id = Number(commandeId);
  const { state } = useLocation() as { state: { message?: string } | null };
  const commande = useCommande(id);
  const droits = useDroits();
  const livrer = peutLivrer(droits);
  const retourner = peutRetourner(droits); // E-5
  const titre = nomDeLaCommande(commande.data?.numero);
  useRetenirOuverte("commande", commande.data?.id); // E-44

  // Une relecture en arrière-plan qui échoue garde la commande déjà lue
  // (TanStack relit au retour sur l'onglet) : l'erreur ne s'affiche que sans elle.
  if (
    !(Number.isInteger(id) && id > 0) ||
    (commande.isError && !commande.data)
  ) {
    return (
      <Page titre={titre} fil={FIL}>
        <LectureEnEchec erreur={commande.error} />
      </Page>
    );
  }
  if (!commande.data) {
    return (
      <Page titre={titre} fil={FIL}>
        <Alert>
          <AlertDescription>Chargement de la commande…</AlertDescription>
        </Alert>
      </Page>
    );
  }

  const lue = commande.data;
  const { titre: titreEtat, texte } = etat(lue);
  // Un article sur deux sites se modifie aussi : l'écran désigne chaque ligne
  // par son article et son site (E-27 ; le masque de T770 est retiré).
  const modifiable = !lue.figee_le;
  const aLivrer = nombreDArticles(
    lue.lignes.filter((ligne) => quantiteLisible(ligne.reste) !== "0"),
  );
  return (
    <Page
      titre={titre}
      fil={FIL}
      sousTitre={`${lue.client_nom}. ${nomAvecNature(lue.magasin_nom, "magasin")}, ${dateHeureLongue(lue.date_reelle)}.`}
    >
      {state?.message && (
        <Alert variant="succes">
          <AlertTitle>{state.message}</AlertTitle>
          <AlertDescription>
            {lue.figee_le
              ? texte
              : "Rien n'est encore livré : elle se modifie tant que c'est le cas."}
          </AlertDescription>
        </Alert>
      )}
      {/* Après une livraison ou un retour : ce que le serveur a constaté (ADR 0027). */}
      <AvertissementStockNegatif negatifs={negatifsRecus(state)} />
      <div className="pas-a-l-impression flex flex-wrap gap-2">
        <ImprimerPdf chemin={`/api/commandes/${lue.id}`} />
        <Button asChild variant="outline">
          <Link
            to={`/rapports/mouvements?${new URLSearchParams({ commande: lue.numero })}`}
          >
            Journal des mouvements
          </Link>
        </Button>
      </div>
      <ReferenceDeLaCommande commande={lue} />
      <Card aria-labelledby="titre-lignes">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="titre-lignes" className="text-lg font-bold">
            Articles commandés
          </h2>
          <p>
            <strong>{titreEtat}</strong>
            {lue.soldee_le ? "" : ` · À livrer : ${articles(aLivrer)}`}
          </p>
        </div>
        {!state?.message && <p className="text-muted-foreground">{texte}</p>}
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Article</TableHead>
                <TableHead>Site</TableHead>
                <TableHead className="text-right">Commandé</TableHead>
                <TableHead className="text-right">Livré</TableHead>
                <TableHead className="text-right">Reste à livrer</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lue.lignes.map((ligne) => (
                <TableRow key={ligne.id}>
                  <TableCell>
                    <span className="font-semibold">{ligne.article_nom}</span>
                    <span className="block text-sm text-muted-foreground">
                      {ligne.article_code}
                    </span>
                  </TableCell>
                  <TableCell>{nomDuSiteDeLaLigne(lue, ligne)}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {avecUnite(quantiteLisible(ligne.quantite), ligne.unite)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {quantiteLisible(ligne.livre)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {avecUnite(quantiteLisible(ligne.reste), ligne.unite)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Card>
      <AnnulationsDeLaCommande commande={lue} />
      <BarreValidation
        fixe={false}
        resume={
          <>
            <strong>{articles(nombreDArticles(lue.lignes))}</strong> pour{" "}
            {lue.client_nom}
          </>
        }
      >
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline">
            <Link to="/commandes/nouvelle">Nouvelle commande</Link>
          </Button>
          {modifiable && (
            <Button asChild variant="outline">
              <Link to={`/commandes/${lue.id}/modifier`}>
                Modifier la commande
              </Link>
            </Button>
          )}
          {retourner && lue.lignes.some((ligne) => !estVide(ligne.livre)) && (
            <Button asChild variant="outline">
              <Link to={cheminRetours(lue.id)}>Enregistrer un retour</Link>
            </Button>
          )}
          {!lue.soldee_le && livrer && (
            <Button asChild>
              <Link to={cheminLivraison(lue.id)}>Livrer cette commande</Link>
            </Button>
          )}
        </div>
      </BarreValidation>
    </Page>
  );
}
