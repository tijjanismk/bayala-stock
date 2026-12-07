import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { api, lireJetonCsrf } from "@/api/client";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { CLE_MOI, lireMoi, type EtatConnexion } from "@/coque/moi";
import { viderDerniersOuverts } from "@/coque/palette/derniers";
import { PageSeule } from "@/coque/Session";

const MESSAGE_SERVEUR =
  "Le serveur n'a pas pu traiter la demande. Réessayez dans un instant.";
const MESSAGE_INJOIGNABLE =
  "Serveur injoignable. Vérifiez la connexion, puis réessayez.";
const MESSAGE_JETON =
  "La page a expiré. Réessayez : elle vient d'être renouvelée.";

/** `detail` d'une réponse au format `Erreur`, sinon null (422 de ninja, 500 en HTML). */
function detailDe(corps: unknown): string | null {
  if (corps && typeof corps === "object" && "detail" in corps) {
    const detail = (corps as { detail: unknown }).detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return null;
}

/** Écran demandé avant le renvoi, s'il est une adresse de l'application. */
function adresseDeRetour(depuis: string | undefined): string {
  if (!depuis?.startsWith("/") || depuis.startsWith("//")) return "/";
  if (depuis.startsWith("/connexion")) return "/";
  return depuis;
}

/**
 * Écran de connexion (E-1b) : identifiant et mot de passe, sans inscription.
 * Champs nommés pour le remplissage automatique (1.3.5 du WCAG 2.2) ; le
 * gestionnaire de mots de passe et le collage restent permis (3.3.8) ; le
 * refus s'affiche au-dessus du bouton, en toutes lettres.
 */
export function Connexion() {
  const requetes = useQueryClient();
  const naviguer = useNavigate();
  const etat = useLocation().state as EtatConnexion;
  const depuis = adresseDeRetour(etat?.depuis);
  const id = useId();
  const [identifiant, setIdentifiant] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  // Premier appel : pose le cookie CSRF ; déjà connecté, on repart.
  const { data: moi } = useQuery({
    queryKey: CLE_MOI,
    queryFn: lireMoi,
    staleTime: Infinity,
  });
  const administration = moi?.administration === true;
  useEffect(() => {
    if (administration) window.location.replace("/admin/");
  }, [administration]);

  if (administration) {
    return (
      <PageSeule titre="Administration">
        <Button asChild>
          <a href="/admin/">Ouvrir l’administration</a>
        </Button>
      </PageSeule>
    );
  }
  if (moi) return <Navigate to={depuis} replace />;

  const seConnecter = async (evenement: FormEvent<HTMLFormElement>) => {
    evenement.preventDefault();
    if (envoi) return;
    setEnvoi(true);
    setErreur(null);
    try {
      if (!lireJetonCsrf()) await api.GET("/api/moi");
      const { data, error, response } = await api.POST("/api/connexion", {
        body: { identifiant, mot_de_passe: motDePasse },
      });
      if (data) {
        // Une session neuve repart sans les derniers ouverts d'une autre,
        // même arrivée tout droit sur cette page (E-44).
        viderDerniersOuverts();
        requetes.setQueryData(CLE_MOI, data);
        if (!data.administration) await naviguer(depuis, { replace: true });
        return;
      }
      if (response.status === 403) {
        // Jeton absent ou périmé : le relire pour le prochain essai.
        await api.GET("/api/moi");
        setErreur(MESSAGE_JETON);
      } else {
        setErreur(detailDe(error) ?? MESSAGE_SERVEUR);
      }
    } catch {
      setErreur(MESSAGE_INJOIGNABLE);
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <PageSeule titre="Connexion">
      <form onSubmit={seConnecter} className="flex flex-col gap-3" noValidate>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${id}-identifiant`}>Identifiant</Label>
          <Input
            id={`${id}-identifiant`}
            name="identifiant"
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
            value={identifiant}
            onChange={(e) => setIdentifiant(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${id}-mot-de-passe`}>Mot de passe</Label>
          <Input
            id={`${id}-mot-de-passe`}
            name="mot-de-passe"
            type="password"
            autoComplete="current-password"
            required
            value={motDePasse}
            onChange={(e) => setMotDePasse(e.target.value)}
          />
        </div>
        {erreur && (
          <Alert variant="refus">
            <AlertTitle>La connexion a échoué.</AlertTitle>
            <AlertDescription>{erreur}</AlertDescription>
          </Alert>
        )}
        <Button type="submit" disabled={envoi}>
          {envoi ? "Connexion…" : "Se connecter"}
        </Button>
        <p className="text-sm text-muted-foreground">
          Mot de passe oublié ? L'administrateur vous en donne un nouveau.
        </p>
      </form>
    </PageSeule>
  );
}
