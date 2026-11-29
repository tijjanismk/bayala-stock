import { Link, Navigate, useParams } from "react-router";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import {
  articles,
  nomDeLaCommande,
  useCommande,
} from "@/pages/commandes/commandes";
import { estVide } from "@/pages/commandes/livraison";
import {
  cheminRetour,
  useLivraisons,
  type Livraison,
  siteDeLaLivraison,
} from "@/pages/commandes/retour";
import { RefusLu } from "@/pages/saisie";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";
import { nomAvecNature } from "@/lib/sites";

/** Une lecture de livraisons qui échoue : le message du serveur, ou la connexion. */
export function LivraisonsEnEchec({ erreur }: { erreur: unknown }) {
  return (
    <Alert variant="refus">
      <AlertTitle>Les livraisons ne se chargent pas</AlertTitle>
      <AlertDescription>
        {erreur instanceof RefusLu
          ? erreur.refus.detail
          : "La connexion a coupé : les livraisons ne se sont pas lues. Vérifiez la connexion, puis rechargez la page."}
      </AlertDescription>
    </Alert>
  );
}

/** Une livraison dont une ligne a encore du retournable, lu du serveur. */
function aDuRetournable(livraison: Livraison): boolean {
  return livraison.lignes.some((ligne) => !estVide(ligne.retournable));
}

/**
 * Les livraisons d'une commande, d'où part un retour (E-5) : on choisit celle
 * d'où vient la marchandise rendue. Une commande livrée une seule fois ouvre
 * tout de suite son retour (T336).
 */
export function LivraisonsARetourner() {
  const { commandeId } = useParams();
  const id = Number(commandeId);
  const valide = Number.isInteger(id) && id > 0;
  const commande = useCommande(id);
  const livraisons = useLivraisons(id);
  const numero = commande.data?.numero;
  const titre = numero
    ? `Retour sur la commande ${numero}`
    : "Retour d'un client";
  const fil = [
    { texte: "Accueil", chemin: "/" },
    { texte: "Retours", chemin: "/retours" },
    ...(valide
      ? [{ texte: nomDeLaCommande(numero), chemin: `/commandes/${id}` }]
      : []),
  ];

  if (!valide || (commande.isError && !commande.data)) {
    return (
      <Page titre={titre} fil={fil}>
        <LectureEnEchec erreur={commande.error} />
      </Page>
    );
  }
  if (livraisons.isError && !livraisons.data) {
    return (
      <Page titre={titre} fil={fil}>
        <LivraisonsEnEchec erreur={livraisons.error} />
      </Page>
    );
  }
  if (!commande.data || !livraisons.data) {
    return (
      <Page titre={titre} fil={fil}>
        <Alert>
          <AlertDescription>Chargement des livraisons…</AlertDescription>
        </Alert>
      </Page>
    );
  }

  const lue = commande.data;
  const liste = livraisons.data;
  if (liste.length === 1) {
    return <Navigate to={cheminRetour(id, liste[0].id)} replace />;
  }
  return (
    <Page
      titre={titre}
      fil={fil}
      sousTitre={`${lue.client_nom}, ${nomAvecNature(lue.magasin_nom, "magasin", false)}. Choisissez la livraison d'où vient la marchandise rendue.`}
    >
      {liste.length === 0 ? (
        <Card>
          <p className="font-semibold">
            Rien n'a encore été livré sur cette commande : il n'y a rien à
            reprendre.
          </p>
          <p>
            <Link
              to={`/commandes/${id}`}
              className="inline-block py-2 text-bleu underline underline-offset-4"
            >
              Voir la fiche de la commande
            </Link>
          </p>
        </Card>
      ) : (
        <ul aria-label="Livraisons de la commande" className="space-y-3">
          {liste.map((livraison) => {
            const rendu = livraison.lignes.filter(
              (ligne) => !estVide(ligne.retourne),
            ).length;
            return (
              <li key={livraison.id}>
                <Card className="space-y-2">
                  <h2 className="font-semibold">
                    Livraison {livraison.numero}, du{" "}
                    {dateHeureLongue(livraison.date_reelle)}
                  </h2>
                  <p className="text-sm">
                    Livrée depuis :{" "}
                    {siteDeLaLivraison(livraison, lue.magasin_id)}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {articles(livraison.lignes.length)}, par {livraison.auteur}
                    {rendu > 0 ? ` · Déjà rendu : ${articles(rendu)}` : ""}
                  </p>
                  <ul className="text-sm">
                    {livraison.lignes.map((ligne) => (
                      <li key={ligne.article_id}>
                        {ligne.article_nom} : livré{" "}
                        {quantiteLisible(ligne.livre)}
                        {estVide(ligne.retourne)
                          ? ""
                          : `, déjà rendu ${quantiteLisible(ligne.retourne)}`}
                      </li>
                    ))}
                  </ul>
                  {aDuRetournable(livraison) ? (
                    <Link
                      to={cheminRetour(id, livraison.id)}
                      className="inline-flex min-h-11 items-center text-bleu underline underline-offset-4"
                    >
                      Retour sur la livraison {livraison.numero}
                    </Link>
                  ) : (
                    <p className="font-semibold">Tout est déjà rendu.</p>
                  )}
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </Page>
  );
}
