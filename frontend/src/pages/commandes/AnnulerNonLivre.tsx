import { useId, useState, type RefObject } from "react";
import { ChampDate } from "@/components/formulaire/ChampDate";
import {
  BoutonsFiges,
  MessageEnvoi,
} from "@/components/formulaire/MessageEnvoi";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { usePeutAntidater } from "@/coque/moi";
import {
  nomDuSiteDeLaLigne,
  type Commande,
  type LigneCommande,
} from "@/pages/commandes/commandes";
import {
  CAUSES,
  cleDuChamp,
  lignesAnnulees,
  type DesignationDeLigne,
  type AnnulationSortie,
  type Cause,
  type CorpsAnnulation,
  type DetailRefus,
} from "@/pages/commandes/livraison";
import {
  avecUnite,
  dateReelle,
  jourABamako,
  retenirEntree,
} from "@/pages/saisie";
import type { useGeste } from "@/pages/useGeste";
import { quantiteLisible } from "@/stock/formats";

/** La clé d'une ligne de commande : son article à son site (ADR 0022). */
function cle(ligne: Pick<LigneCommande, "article_id" | "site_id">): string {
  return cleDuChamp(ligne.article_id, ligne.site_id);
}

type GesteAnnulation = ReturnType<
  typeof useGeste<CorpsAnnulation, AnnulationSortie>
>;

/**
 * Fenêtre « Annuler le non-livré » (E-4 ; H5, H59, B11), montrée au chef
 * seul par l'écran de livraison. Elle est la confirmation de plus de la
 * règle 5 : rien ne part avant « Confirmer l'annulation », placé dans la
 * fenêtre, loin du bouton qui l'ouvre. Aucune cause n'est cochée d'avance ;
 * cause, motif et quantités sont jugés par le serveur, dont les refus se
 * placent sous leur champ.
 *
 * Le geste (`useGeste`) vit dans l'écran : fermer la fenêtre ne perd pas une
 * saisie figée, et la rouvrir montre « Réessayer le même envoi ».
 */
export function AnnulerNonLivre({
  ouverte,
  onOuverte,
  commande,
  lignes,
  geste,
  detail,
  onAnnulee,
  onAbandon,
  apresAbandon,
  retour,
}: {
  ouverte: boolean;
  onOuverte: (ouverte: boolean) => void;
  commande: Commande;
  /** Les lignes qui ont encore un reste à livrer. */
  lignes: LigneCommande[];
  geste: GesteAnnulation;
  detail: DetailRefus;
  onAnnulee: (rendu: AnnulationSortie) => void;
  /**
   * « Abandonner cette saisie » : l'écran relit la commande et rouvre la
   * fenêtre vide (T320).
   */
  onAbandon: () => void;
  /** La fenêtre vient d'être rouverte vide après un abandon : elle le dit. */
  apresAbandon: boolean;
  /** Le bouton qui ouvre la fenêtre : il reprend le focus à la fermeture. */
  retour: RefObject<HTMLButtonElement | null>;
}) {
  const id = useId();
  const peutAntidater = usePeutAntidater();
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  // Ni portée, ni cause, ni quantité d'avance (E-25, T154) : le serveur ne
  // refuse plus faute de stock, plus rien n'est proposé d'après un manque
  // (ADR 0027, E-36).
  const [quoi, setQuoi] = useState<"lignes" | "tout" | null>(null);
  const [quantites, setQuantites] = useState<Record<string, string>>(() =>
    Object.fromEntries(lignes.map((ligne) => [cle(ligne), ""])),
  );
  const [cause, setCause] = useState<Cause | null>(null);
  const [motif, setMotif] = useState("");
  const [envoyes, setEnvoyes] = useState<DesignationDeLigne[]>([]);
  // Le refus d'un envoi d'avant ne s'affiche pas dans une fenêtre rouverte :
  // seulement après un envoi depuis cette ouverture, ou saisie figée (T322).
  const [aEnvoye, setAEnvoye] = useState(false);
  const montrer = aEnvoye || geste.figee;
  const refus = montrer ? geste.refus : null;
  const champs = montrer ? detail.champs : {};

  // Le refus d'une ligne se pose sous elle : le rang compte les lignes envoyées,
  // dans l'ordre saisi ; sans lui, l'article et le site que le serveur nomme.
  const erreurs = new Map<string, string>();
  for (const [rang, message] of refus?.lignes ?? []) {
    const lue = detail.lignes.find((ligne) => ligne.rang === rang);
    const visee =
      envoyes[rang - 1] ??
      (lue && lue.article !== null && lue.site !== null
        ? { article: lue.article, site: lue.site }
        : undefined);
    if (visee) erreurs.set(cleDuChamp(visee.article, visee.site), message);
  }
  const erreurCause = champs.cause;
  const erreurMotif = champs.motif;

  const confirmer = async () => {
    if (geste.figee || quoi === null) return;
    const choisies = lignesAnnulees(
      lignes.map((ligne) => ({
        article: ligne.article_id,
        site: ligne.site_id,
        quantite: quantites[cle(ligne)] ?? "",
      })),
    );
    const envoi = quoi === "tout" ? [] : choisies.envoyes;
    setEnvoyes(envoi);
    setAEnvoye(true);
    // Sans cause choisie, la clé ne part pas : le serveur dit « obligatoire »
    // sous le champ (T318). Le corps n'a donc pas toujours la forme du type.
    const corps = {
      ...(cause ? { cause } : {}),
      motif,
      ...(peutAntidater && jour !== null
        ? { date_reelle: dateReelle(jour) }
        : {}),
      ...(quoi === "tout"
        ? { toute_la_commande: true }
        : { lignes: choisies.lignes }),
    } as CorpsAnnulation;
    const issue = await geste.envoyer(
      corps,
      envoi.map((designee) => designee.article),
    );
    if (issue && "enregistre" in issue) onAnnulee(issue.enregistre);
  };

  return (
    <Dialog open={ouverte} onOpenChange={onOuverte}>
      <DialogContent
        onCloseAutoFocus={(evenement) => {
          // Radix ne rend le focus qu'à un `DialogTrigger` ; la fenêtre
          // s'ouvre aussi depuis un refus, par un bouton de l'écran.
          if (!retour.current) return;
          evenement.preventDefault();
          retour.current.focus();
        }}
      >
        <DialogHeader>
          <DialogTitle>Annuler le non-livré</DialogTitle>
          <DialogDescription>
            Commande {commande.numero} de {commande.client_nom}. Ces quantités
            ne seront jamais livrées. Une annulation est définitive : une
            quantité annulée à tort se ressaisit dans une nouvelle commande.
          </DialogDescription>
        </DialogHeader>
        <MessageEnvoi
          refus={refus}
          figee={geste.figee}
          abandonnee={apresAbandon && !aEnvoye}
          geste="L'annulation"
          verifier="Vérifiez le reste à livrer sur la fiche de la commande avant de la refaire."
        />
        <form
          className="space-y-3"
          onKeyDown={retenirEntree}
          onSubmit={(evenement) => evenement.preventDefault()}
        >
          {peutAntidater && (
            <fieldset disabled={geste.figee}>
              <ChampDate
                id={`${id}-date`}
                libelle="Date de l'annulation"
                jour={jour}
                aujourdhui={aujourdhui}
                onChange={setJour}
              />
            </fieldset>
          )}
          <fieldset className="space-y-1" disabled={geste.figee}>
            <legend className="font-semibold">Quoi annuler</legend>
            <label className="flex min-h-11 cursor-pointer items-center gap-2">
              <input
                type="radio"
                name={`${id}-quoi`}
                className="size-5 accent-bleu"
                checked={quoi === "tout"}
                onChange={() => setQuoi("tout")}
              />
              Tout le reste de la commande
            </label>
            <label className="flex min-h-11 cursor-pointer items-center gap-2">
              <input
                type="radio"
                name={`${id}-quoi`}
                className="size-5 accent-bleu"
                checked={quoi === "lignes"}
                onChange={() => setQuoi("lignes")}
              />
              Seulement les quantités ci-dessous
            </label>
          </fieldset>
          {quoi === "lignes" && (
            <ul className="space-y-1" aria-label="Quantités à annuler">
              {lignes.map((ligne) => {
                const champ = `${id}-q-${cle(ligne)}`;
                const erreur = erreurs.get(cle(ligne));
                return (
                  <li
                    key={ligne.id}
                    className="space-y-1 border-b border-input py-2 last:border-b-0"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0 flex-1 basis-40">
                        <p className="font-semibold">
                          {ligne.article_nom}
                          <span className="font-normal">
                            , {nomDuSiteDeLaLigne(commande, ligne)}
                          </span>
                        </p>
                        <p className="text-sm text-muted-foreground">
                          Reste{" "}
                          {avecUnite(quantiteLisible(ligne.reste), ligne.unite)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Label htmlFor={champ} className="text-sm">
                          À annuler
                          <span className="sr-only">
                            {" "}
                            : {ligne.article_nom},{" "}
                            {nomDuSiteDeLaLigne(commande, ligne)}, en{" "}
                            {ligne.unite}
                          </span>
                        </Label>
                        <Input
                          id={champ}
                          inputMode="decimal"
                          autoComplete="off"
                          className="w-24 text-right"
                          disabled={geste.figee}
                          value={quantites[cle(ligne)] ?? ""}
                          aria-invalid={!!erreur}
                          aria-describedby={
                            erreur ? `${champ}-erreur` : undefined
                          }
                          onChange={(evenement) =>
                            setQuantites((avant) => ({
                              ...avant,
                              [cle(ligne)]: evenement.target.value,
                            }))
                          }
                        />
                        <span className="text-sm">{ligne.unite}</span>
                      </div>
                    </div>
                    {erreur && (
                      <p
                        id={`${champ}-erreur`}
                        role="alert"
                        className="text-sm font-semibold text-refus"
                      >
                        {erreur}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          <fieldset
            className="space-y-1"
            disabled={geste.figee}
            aria-describedby={erreurCause ? `${id}-cause-erreur` : undefined}
          >
            <legend className="font-semibold">Cause</legend>
            {CAUSES.map((choix) => (
              <label
                key={choix.valeur}
                className="flex min-h-11 cursor-pointer items-center gap-2"
              >
                <input
                  type="radio"
                  name={`${id}-cause`}
                  value={choix.valeur}
                  className="size-5 accent-bleu"
                  checked={cause === choix.valeur}
                  onChange={() => setCause(choix.valeur)}
                />
                {choix.texte}
              </label>
            ))}
            {erreurCause && (
              <p
                id={`${id}-cause-erreur`}
                role="alert"
                className="text-sm font-semibold text-refus"
              >
                {erreurCause}
              </p>
            )}
          </fieldset>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-motif`}>Motif</Label>
            <p
              id={`${id}-motif-aide`}
              className="text-sm text-muted-foreground"
            >
              Obligatoire. Exemple : « Arrivage de riz attendu le 2 décembre. »
            </p>
            <Textarea
              id={`${id}-motif`}
              value={motif}
              maxLength={500}
              disabled={geste.figee}
              aria-invalid={!!erreurMotif}
              aria-describedby={`${id}-motif-aide${erreurMotif ? ` ${id}-motif-erreur` : ""}`}
              onChange={(evenement) => setMotif(evenement.target.value)}
            />
            {erreurMotif && (
              <p
                id={`${id}-motif-erreur`}
                role="alert"
                className="text-sm font-semibold text-refus"
              >
                {erreurMotif}
              </p>
            )}
          </div>
        </form>
        {quoi === null && !geste.figee && (
          <p id={`${id}-raison`} className="text-sm text-muted-foreground">
            Choisissez d'abord ce qu'il faut annuler : « Confirmer l'annulation
            » reste inactif tant que ce choix manque.
          </p>
        )}
        <DialogFooter>
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={() => {
                void geste.reessayer().then((issue) => {
                  if (issue && "enregistre" in issue)
                    onAnnulee(issue.enregistre);
                });
              }}
              onAbandonner={onAbandon}
            />
          ) : (
            <>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  Ne rien annuler
                </Button>
              </DialogClose>
              <Button
                type="button"
                disabled={geste.envoi || quoi === null}
                aria-describedby={quoi === null ? `${id}-raison` : undefined}
                onClick={() => void confirmer()}
              >
                {geste.envoi ? "Annulation…" : "Confirmer l'annulation"}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
