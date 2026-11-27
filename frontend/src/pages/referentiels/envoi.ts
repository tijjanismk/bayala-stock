import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { enRefus } from "@/pages/referentiels/erreurs";

const AUCUN_CHAMP: string[] = [];

/**
 * Envoi d'un formulaire d'E-2 : un seul envoi à la fois, même sur un double
 * clic (le bouton ne se désactive qu'au rendu suivant) ; après un refus, le
 * focus va au premier champ visé, sinon au message, une fois affiché. Les
 * champs ont pour id `<prefixe>-<nom>`, le message `<prefixe>-refus`.
 * `cle` nomme l'envoi pour qui veut savoir s'il est en cours (`useIsMutating`).
 */
export function useEnvoi<T>({
  cle,
  prefixe,
  champs = AUCUN_CHAMP,
  envoyer,
  apres,
}: {
  cle: readonly unknown[];
  prefixe: string;
  champs?: string[];
  envoyer: () => Promise<T>;
  apres: (resultat: T) => unknown;
}) {
  const verrou = useRef(false);
  const envoi = useMutation({
    mutationKey: cle,
    mutationFn: envoyer,
    onSuccess: apres,
    onSettled: () => {
      verrou.current = false;
    },
  });

  useEffect(() => {
    if (!envoi.error) return;
    const refus = enRefus(envoi.error);
    const premier = champs.find((nom) => nom in refus.champs) ?? "refus";
    document.getElementById(`${prefixe}-${premier}`)?.focus();
  }, [envoi.error, champs, prefixe]);

  return {
    refus: envoi.error ? enRefus(envoi.error) : null,
    enCours: envoi.isPending,
    envoyer: () => {
      if (verrou.current) return;
      verrou.current = true;
      envoi.mutate();
    },
    oublier: () => envoi.reset(),
  };
}
