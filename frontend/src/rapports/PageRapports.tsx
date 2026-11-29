import { Link } from "react-router";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import { SECTIONS_RAPPORTS, sectionsPermises } from "./liste";
import { TITRE_DE_BLOC } from "@/components/LienDeLigne";

/** La page « Rapports » (E-9) : un lien par rapport permis, rangé par section. */
export function PageRapports() {
  const session = useSession();
  const sections = sectionsPermises(
    SECTIONS_RAPPORTS,
    session?.moi.droits ?? null,
  );
  return (
    <Page
      titre="Rapports"
      sousTitre="Chaque rapport s'imprime et s'exporte en Excel."
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <div className="space-y-6">
        {sections.map((section) => (
          <section key={section.titre} className="space-y-2">
            <h2 className="text-lg font-semibold">{section.titre}</h2>
            <ul className="divide-y divide-border rounded-md border border-border bg-card">
              {section.rapports.map((rapport) => (
                <li key={rapport.chemin}>
                  <Link
                    to={rapport.chemin}
                    className="group flex min-h-11 flex-col justify-center px-4 py-3 hover:bg-bleu-pale focus-visible:bg-bleu-pale"
                  >
                    <span className={TITRE_DE_BLOC}>{rapport.titre}</span>
                    <span className="text-sm text-muted-foreground">
                      {rapport.detail}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </Page>
  );
}
