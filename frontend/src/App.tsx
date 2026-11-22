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

/** Page de départ du squelette : prouve la chaîne navigateur, API, base. */
export function App() {
  const { data: etat } = useQuery({
    queryKey: ["sante"],
    queryFn: lireEtatServeur,
  });

  return (
    <main className="mx-auto max-w-xl p-4">
      <h1 className="text-2xl font-semibold">Bayala Stock</h1>
      <p role="status" className="mt-2 text-muted-foreground">
        {etat ? libelles[etat] : "Vérification du serveur…"}
      </p>
    </main>
  );
}
