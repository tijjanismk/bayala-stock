import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";

type EtatServeur = "en ligne" | "base injoignable" | "serveur injoignable";

const libelles: Record<EtatServeur, string> = {
  "en ligne": "Serveur et base en ligne",
  "base injoignable": "Le serveur répond, mais pas la base de données",
  "serveur injoignable": "Serveur injoignable",
};

async function lireEtatServeur(): Promise<EtatServeur> {
  try {
    const { data, response } = await api.GET("/api/sante");
    if (data?.etat === "ok") return "en ligne";
    if (response.status === 503) return "base injoignable";
    return "serveur injoignable";
  } catch {
    return "serveur injoignable";
  }
}

/** État du serveur, en bas de l'accueil (T230) : la sonde du squelette (S-0). */
export function EtatServeur() {
  const { data: etat } = useQuery({
    queryKey: ["sante"],
    queryFn: lireEtatServeur,
  });

  return (
    <p role="status" className="text-sm text-muted-foreground">
      {etat ? libelles[etat] : "Vérification du serveur…"}
    </p>
  );
}
