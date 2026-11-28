import { Button } from "@/components/ui/button";

/** « Exporter en Excel » : le fichier vient du serveur, mêmes filtres que l'écran. */
export function LienExcel({ href }: { href: string }) {
  return (
    <Button asChild variant="outline" className="pas-a-l-impression">
      <a href={href} download className="no-underline">
        Exporter en Excel
      </a>
    </Button>
  );
}
