import { useState } from "react";
import { Button } from "@/components/ui/button";
import { MESSAGE_RESEAU, messageErreur } from "@/stock/donnees";

const NOM_DU_FICHIER = /filename="([^"]+)"/;

function aUnDetail(corps: unknown): boolean {
  return (
    !!corps &&
    typeof corps === "object" &&
    "detail" in corps &&
    typeof corps.detail === "string"
  );
}

/**
 * « Exporter en Excel » (T305) : le fichier vient du serveur, mêmes filtres
 * que l'écran (`lienExcel`). Il est demandé avant d'être enregistré : un
 * refus (403, 404, 422 au-delà du plafond) ou une panne du réseau s'affiche
 * en français sous le bouton, au lieu d'un téléchargement muet.
 */
export function ExportExcel({
  href,
  libelle = "Exporter en Excel",
  echec = "L'export a échoué.",
}: {
  href: string;
  libelle?: string;
  echec?: string;
}) {
  const [enCours, setEnCours] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);

  async function exporter() {
    setEnCours(true);
    setErreur(null);
    try {
      let reponse: Response;
      try {
        reponse = await globalThis.fetch(href, { credentials: "same-origin" });
      } catch {
        setErreur(MESSAGE_RESEAU);
        return;
      }
      if (!reponse.ok) {
        const corps: unknown = await reponse.json().catch(() => null);
        // Le serveur a répondu sans message lisible (un 500 en HTML) : ne pas
        // le dire « sans réponse » (relecture du 28, point 5).
        setErreur(
          aUnDetail(corps)
            ? messageErreur(corps)
            : `Le serveur a répondu par une erreur (${reponse.status}). Réessayez plus tard.`,
        );
        return;
      }
      const fichier = await reponse.blob();
      const nom =
        NOM_DU_FICHIER.exec(
          reponse.headers.get("Content-Disposition") ?? "",
        )?.[1] ?? "rapport.xlsx";
      const adresse = URL.createObjectURL(fichier);
      const lien = document.createElement("a");
      lien.href = adresse;
      lien.download = nom;
      lien.click();
      // libéré plus tard : le révoquer tout de suite peut couper le téléchargement
      setTimeout(() => URL.revokeObjectURL(adresse), 1_000);
    } catch {
      setErreur(MESSAGE_RESEAU);
    } finally {
      setEnCours(false);
    }
  }

  return (
    <div className="pas-a-l-impression space-y-1">
      <Button
        type="button"
        variant="outline"
        disabled={enCours}
        onClick={exporter}
      >
        {enCours ? "Export en cours…" : libelle}
      </Button>
      {erreur && (
        <p role="alert" className="text-sm font-semibold text-refus">
          {echec} {erreur}
        </p>
      )}
    </div>
  );
}
