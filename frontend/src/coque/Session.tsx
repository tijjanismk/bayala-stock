import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, type ReactNode } from "react";
import { Navigate, Outlet, useLocation, useNavigate } from "react-router";
import { api } from "@/api/client";
import { Marque } from "@/components/Marque";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  CLE_MOI,
  ContexteSession,
  lireMoi,
  siteCourant,
  type EtatConnexion,
  type SessionOuverte,
} from "@/coque/moi";
import { viderDerniersOuverts } from "@/coque/palette/derniers";

/**
 * Garde de session (E-1b, T265) : lit `/api/moi`, renvoie à `/connexion` sans
 * session, et donne à la coque l'utilisateur, ses droits et le site courant.
 */
export function Session() {
  const requetes = useQueryClient();
  const naviguer = useNavigate();
  const { pathname, search } = useLocation();
  const {
    data: moi,
    isError,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: CLE_MOI,
    queryFn: lireMoi,
    staleTime: Infinity,
  });

  const session = useMemo<SessionOuverte | null>(() => {
    if (!moi) return null;
    return {
      moi,
      site: siteCourant(moi),
      changerMagasin: async (magasin) => {
        let resultat;
        try {
          resultat = await api.POST("/api/magasin-courant", {
            body: { magasin },
          });
        } catch {
          return "Le magasin n’a pas été changé. Vérifiez la connexion.";
        }
        if (!resultat.data)
          return resultat.error?.detail ?? "Le magasin n’a pas été changé.";
        await requetes.cancelQueries();
        requetes.removeQueries({
          predicate: (requete) => requete.queryKey[0] !== CLE_MOI[0],
        });
        viderDerniersOuverts();
        requetes.setQueryData(CLE_MOI, resultat.data);
        await naviguer("/", { replace: true });
        return null;
      },
      deconnecter: async () => {
        try {
          const { response } = await api.POST("/api/deconnexion");
          // 401 : la session était déjà fermée, le but est atteint.
          if (!response.ok && response.status !== 401) {
            return "La déconnexion n'a pas abouti. Réessayez.";
          }
        } catch {
          return "Serveur injoignable : vous êtes encore connecté. Réessayez.";
        }
        // Rien de la personne précédente ne reste sur un poste partagé (T269).
        requetes.clear();
        viderDerniersOuverts(); // E-44 : les derniers ouverts aussi
        await naviguer("/connexion", { replace: true });
        return null;
      },
    };
  }, [moi, requetes, naviguer]);

  // Plus de session (expirée, fermée ailleurs) : la personne suivante sur ce
  // poste ne voit pas les derniers ouverts de la précédente (E-44).
  useEffect(() => {
    if (moi === null) viderDerniersOuverts();
  }, [moi]);

  if (moi === null) {
    const etat: EtatConnexion = { depuis: pathname + search };
    return <Navigate to="/connexion" replace state={etat} />;
  }
  if (session) {
    return (
      <ContexteSession.Provider value={session}>
        <Outlet />
      </ContexteSession.Provider>
    );
  }
  if (isError) {
    return (
      <PageSeule titre="Serveur injoignable">
        <p role="alert">
          Impossible de savoir qui est connecté : le serveur ne répond pas comme
          prévu. Vérifiez la connexion, puis réessayez.
        </p>
        <Button onClick={() => refetch()} disabled={isFetching}>
          Réessayer
        </Button>
      </PageSeule>
    );
  }
  return (
    <main id="contenu" className="chargement-application">
      <div className="carte-chargement">
        <Marque className="marque-chargement" />
        <h1>Bayala Stock</h1>
        <p role="status">Chargement…</p>
        <div className="barre-chargement" aria-hidden="true" />
      </div>
    </main>
  );
}

/** Page hors de la coque pour la connexion et ses erreurs. */
export function PageSeule({
  titre,
  children,
}: {
  titre: string;
  children: ReactNode;
}) {
  return (
    <main
      id="contenu"
      className="grid min-h-dvh place-items-center bg-background p-3"
    >
      <title>{`${titre}, Bayala Stock`}</title>
      <Card className="w-full max-w-sm">
        <p className="flex items-center gap-2 font-bold">
          <Marque />
          Bayala Stock
        </p>
        <h1 className="text-2xl leading-tight font-bold">{titre}</h1>
        {children}
      </Card>
    </main>
  );
}
