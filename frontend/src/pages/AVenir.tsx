import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";

/** Écran d'une entrée du menu qui n'est pas encore fait (T228). */
export function AVenir({ titre }: { titre: string }) {
  return (
    <Page titre={titre} fil={[{ texte: "Accueil", chemin: "/" }]}>
      <Card>
        <p>
          Cet écran n'est pas encore fait. Il viendra avec sa tâche du plan.
        </p>
        <div>
          <Button asChild>
            <Link to="/" className="no-underline">
              Revenir à l'accueil
            </Link>
          </Button>
        </div>
      </Card>
    </Page>
  );
}

/** Adresse inconnue. */
export function Introuvable() {
  return (
    <Page titre="Page introuvable" fil={[{ texte: "Accueil", chemin: "/" }]}>
      <Card>
        <p>
          Cette adresse ne mène à aucun écran. Vérifiez-la, ou repartez de
          l'accueil.
        </p>
        <div>
          <Button asChild>
            <Link to="/" className="no-underline">
              Revenir à l'accueil
            </Link>
          </Button>
        </div>
      </Card>
    </Page>
  );
}
