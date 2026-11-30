import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import { AIDE_REFERENCE, nomDeLaCommande } from "@/pages/commandes/commandes";
import { cheminLivraison } from "@/pages/commandes/livraison";
import { lireRefus, RefusLu } from "@/pages/saisie";
import { dateHeureCourte, nombreLisible } from "@/stock/formats";
import { nomAvecNature } from "@/lib/sites";
import { TITRE_DE_BLOC } from "@/components/LienDeLigne";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const PAR_PAGE = 50;

/**
 * « Livrer » (E-4, maquette livrer.html) : les commandes pas encore soldées,
 * celles du magasin courant s'il en est un, sinon toutes celles du périmètre
 * (le serveur filtre). L'API ne rend pas le reste par commande : l'état se
 * lit de ses dates, « Jamais livrée » ou « En cours de livraison » (T319).
 * E-18 : chaque commande montre sa référence, et le champ « Référence » cherche
 * un morceau de celle-ci parmi elles (le serveur compare, T521).
 */
export function ListeALivrer() {
  const site = useSession()?.site ?? null;
  const magasin = site?.nature === "magasin" ? site : null;
  const [page, setPage] = useState(1);
  const idRecherche = useId();
  const [saisi, setSaisi] = useState("");
  // La recherche part à la validation, pas à chaque touche ; elle reste dans
  // l'écran, jamais dans l'adresse.
  const [reference, setReference] = useState("");
  const liste = useQuery({
    queryKey: ["commandes", "ouvertes", magasin?.id ?? null, reference, page],
    // Une recherche ne vide pas l'écran : le champ garde son focus pendant la lecture.
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/commandes", {
        params: {
          query: {
            etat: "ouvertes",
            page,
            par_page: PAR_PAGE,
            ...(magasin ? { magasin: magasin.id } : {}),
            ...(reference ? { reference } : {}),
          },
        },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });

  const ou = magasin
    ? ` du ${nomAvecNature(magasin.nom, "magasin", false)}`
    : "";
  const chercher = (evenement: FormEvent) => {
    evenement.preventDefault();
    setReference(saisi.trim());
    setPage(1);
  };
  const pages = liste.data ? Math.ceil(liste.data.total / PAR_PAGE) : 1;
  return (
    <Page titre="Livrer" fil={FIL}>
      {liste.isError && !liste.data ? (
        <Alert variant="refus">
          <AlertTitle>Les commandes ne se chargent pas</AlertTitle>
          <AlertDescription>
            {liste.error instanceof RefusLu
              ? liste.error.refus.detail
              : "La connexion a coupé : la liste ne s'est pas lue. Vérifiez la connexion, puis rechargez la page."}
          </AlertDescription>
        </Alert>
      ) : !liste.data ? (
        <Alert>
          <AlertDescription>Chargement des commandes…</AlertDescription>
        </Alert>
      ) : (
        <Card aria-labelledby="titre-a-livrer">
          <h2 id="titre-a-livrer" className="text-lg font-bold">
            Commandes à livrer{ou} : {nombreLisible(liste.data.total)}
          </h2>
          <form
            onSubmit={chercher}
            role="search"
            aria-label="Chercher par référence"
            className="flex flex-wrap items-end gap-2"
          >
            <div className="flex min-w-0 flex-1 basis-56 flex-col gap-1.5">
              <Label htmlFor={idRecherche}>Référence</Label>
              <Input
                id={idRecherche}
                type="search"
                autoComplete="off"
                aria-describedby={`${idRecherche}-aide`}
                value={saisi}
                onChange={(evenement) => setSaisi(evenement.target.value)}
                className="w-full"
              />
            </div>
            <Button type="submit" variant="outline">
              Chercher
            </Button>
            {reference && (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setSaisi("");
                  setReference("");
                  setPage(1);
                }}
              >
                Tout afficher
              </Button>
            )}
            <p
              id={`${idRecherche}-aide`}
              className="w-full text-sm text-muted-foreground"
            >
              {AIDE_REFERENCE}
            </p>
          </form>
          {liste.data.elements.length === 0 ? (
            reference ? (
              <p>
                Aucune commande à livrer{ou} n'a une référence qui contient «{" "}
                {reference} ».
              </p>
            ) : (
              <p>
                Aucune commande n'attend de livraison
                {ou}.{" "}
                <Link
                  to="/commandes/nouvelle"
                  className="inline-block py-2 text-bleu underline underline-offset-4"
                >
                  Nouvelle commande
                </Link>
              </p>
            )
          ) : (
            <ul className="divide-y divide-input">
              {liste.data.elements.map((commande) => (
                <li key={commande.id}>
                  <Link
                    to={cheminLivraison(commande.id)}
                    className="group flex min-h-11 flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3 hover:bg-accent"
                  >
                    <span className="min-w-0">
                      <span className={`block ${TITRE_DE_BLOC}`}>
                        {commande.client_nom}
                      </span>
                      <span className="block text-sm text-muted-foreground">
                        {nomDeLaCommande(commande.numero)},{" "}
                        {dateHeureCourte(commande.date_reelle)}
                        {magasin
                          ? ""
                          : `, ${nomAvecNature(commande.magasin_nom, "magasin", false)}`}
                      </span>
                      {commande.reference && (
                        <span className="block break-words text-sm text-muted-foreground">
                          Référence : {commande.reference}
                        </span>
                      )}
                    </span>
                    <span className="text-sm font-semibold">
                      {commande.figee_le
                        ? "En cours de livraison"
                        : "Jamais livrée"}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {pages > 1 && (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((avant) => avant - 1)}
              >
                Précédentes
              </Button>
              <span>
                Page {page} sur {pages}
              </span>
              <Button
                type="button"
                variant="outline"
                disabled={page >= pages}
                onClick={() => setPage((avant) => avant + 1)}
              >
                Suivantes
              </Button>
            </div>
          )}
        </Card>
      )}
    </Page>
  );
}
