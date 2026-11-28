import { useState } from "react";

type Valeurs<C extends string> = Record<C, string>;

function memes<C extends string>(a: Valeurs<C>, b: Valeurs<C>) {
  return (Object.keys(a) as C[]).every((champ) => a[champ] === b[champ]);
}

/**
 * Saisie d'une fiche relue par le serveur (relecture d'E-2 du 2026-11-28,
 * T294) : la saisie se compare à la fiche telle qu'on l'a chargée (`base`),
 * jamais à la fiche relue. Quand la fiche relue change, un champ que
 * l'utilisateur n'a pas touché prend la nouvelle valeur ; un champ qu'il a
 * modifié garde sa saisie. `changes` ne contient que ce qu'il a modifié.
 */
export function useSaisie<C extends string>(source: Valeurs<C>) {
  const [base, setBase] = useState(source);
  const [saisie, setSaisie] = useState(source);

  // Ajustement pendant le rendu, comme le recommande React pour un état qui
  // suit une prop : pas d'effet, pas de rendu intermédiaire faux.
  if (!memes(source, base)) {
    const fusion = { ...saisie };
    for (const champ of Object.keys(source) as C[]) {
      if (saisie[champ] === base[champ]) fusion[champ] = source[champ];
    }
    setBase(source);
    setSaisie(fusion);
  }

  const changes: Partial<Valeurs<C>> = {};
  for (const champ of Object.keys(saisie) as C[]) {
    if (saisie[champ] !== base[champ]) changes[champ] = saisie[champ];
  }

  return {
    saisie,
    changes,
    changer: (champ: C, valeur: string) =>
      setSaisie((avant) => ({ ...avant, [champ]: valeur })),
  };
}
