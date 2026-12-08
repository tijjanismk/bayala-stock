import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";

export function OngletsBilan({ journalier = false }: { journalier?: boolean }) {
  const [adresse] = useSearchParams();
  const commun = new URLSearchParams();
  for (const nom of ["site", "article"]) {
    const valeur = adresse.get(nom);
    if (valeur) commun.set(nom, valeur);
  }
  const periode = new URLSearchParams(commun);
  const journee = new URLSearchParams(commun);
  const jour = adresse.get("jour");
  const debut = adresse.get("depuis");
  if (jour) {
    periode.set("depuis", jour);
    periode.set("jusqua", jour);
  } else if (debut && debut === adresse.get("jusqua")) {
    journee.set("jour", debut);
  }

  return (
    <nav
      aria-label="Vues du bilan"
      className="pas-a-l-impression flex flex-wrap gap-2"
    >
      <Button asChild variant={journalier ? "default" : "outline"}>
        <Link
          to={{
            pathname: "/rapports/bilan-journalier",
            search: journee.toString(),
          }}
          aria-current={journalier ? "page" : undefined}
        >
          Journalier
        </Link>
      </Button>
      <Button asChild variant={journalier ? "outline" : "default"}>
        <Link
          to={{ pathname: "/rapports/bilan", search: periode.toString() }}
          aria-current={!journalier ? "page" : undefined}
        >
          Par période
        </Link>
      </Button>
    </nav>
  );
}
