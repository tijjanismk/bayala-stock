// Contrastes des maquettes (E-0) : node docs/maquettes/contrastes.mjs
// Lit les jetons de :root dans maquettes.css, calcule chaque paire texte/fond
// (WCAG 2.2 : 7:1 pour le texte, 3:1 pour un bord ou un focus), et refuse
// toute couleur ecrite hors de :root. Node standard, aucune dependance.
// Lit aussi formulaires/formulaires.css (E-21), qui n'a pas de :root : aucune
// couleur n'y est permise, et tout jeton qu'elle emploie doit exister.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const TEXTE = 7;
const TRAIT = 3;

// [premier plan, fond, minimum, ou cela sert]
const PAIRES = [
  ["encre", "fond", TEXTE, "texte courant sur la page"],
  ["encre", "carte", TEXTE, "texte courant sur une carte"],
  ["encre", "bleu-pale", TEXTE, "texte d'un choix survole ou retenu"],
  ["encre-douce", "fond", TEXTE, "texte secondaire sur la page"],
  ["encre-douce", "carte", TEXTE, "texte secondaire, aide, placeholder"],
  ["encre-douce", "bleu-pale", TEXTE, "texte secondaire d'un bloc retenu"],
  ["bleu", "carte", TEXTE, "lien sur une carte"],
  ["bleu", "fond", TEXTE, "lien sur la page"],
  ["bleu", "bleu-pale", TEXTE, "lien survole dans une liste"],
  ["blanc", "bleu", TEXTE, "bouton principal, tuile principale, menu courant"],
  ["blanc", "bleu-fonce", TEXTE, "bouton principal survole"],
  ["blanc", "bleu-nuit", TEXTE, "menu et en-tete du telephone"],
  ["bleu-ciel", "bleu-nuit", TEXTE, "titres de groupe du menu"],
  ["bleu-fonce", "bleu-pale", TEXTE, "etat neutre, message d'information"],
  ["succes", "succes-fond", TEXTE, "message et etat de succes"],
  ["succes", "carte", TEXTE, "quantite qui entre, dans un tableau"],
  ["attention", "attention-fond", TEXTE, "message et etat d'attention, ecart"],
  ["refus", "refus-fond", TEXTE, "message de refus, erreur d'une ligne"],
  ["refus", "carte", TEXTE, "quantite qui sort, dans un tableau"],
  ["refus", "bleu-pale", TEXTE, "quantite qui sort, ligne de tableau survolee"],
  ["succes", "bleu-pale", TEXTE, "quantite qui entre, ligne de tableau survolee"],
  ["blanc", "danger", TEXTE, "bouton d'un geste definitif"],
  ["blanc", "refus", TEXTE, "bouton d'un geste definitif, survole"],
  ["bord", "carte", TRAIT, "bord d'un champ ou d'un bouton sur une carte"],
  ["bord", "fond", TRAIT, "bord d'un champ ou d'un bouton sur la page"],
  ["bleu", "fond", TRAIT, "contour du focus sur la page"],
  ["bleu", "carte", TRAIT, "contour du focus sur une carte"],
  ["blanc", "bleu-nuit", TRAIT, "contour du focus dans le menu"],
  ["ocre", "bleu-nuit", TRAIT, "repere de la page courante dans le menu"],
  ["ocre", "bleu", TRAIT, "repere de la page courante, contre le fond du lien"],
  ["bleu-ciel", "bleu-nuit", TRAIT, "bord des boutons de l'en-tete du telephone"],
  ["refus", "carte", TRAIT, "bord d'un champ en erreur"],
  // Formulaires (E-21)
  ["encre", "bleu-ciel", TEXTE, "texte tape, surligne dans une proposition"],
  ["refus", "fond", TEXTE, "erreur sous un champ pose sur la page"],
  ["bleu", "bleu-pale", TRAIT, "bord et coche de la pastille de site choisie"],
  ["bord", "bleu-pale", TRAIT, "bord de la pastille du client choisi"],
  ["refus", "refus-fond", TRAIT, "bord du bandeau d'erreurs"],
  ["bleu-fonce", "carte", TRAIT, "bouton pendant l'envoi, contre la barre"],
  ["attention", "carte", TEXTE, "ecart d'une reception, sous la ligne"],
  ["attention", "attention-fond", TRAIT, "bord du bandeau d'un ecart"],
  ["attention", "carte", TRAIT, "bord gauche d'une ligne en ecart"],
];

const dossier = dirname(fileURLToPath(import.meta.url));
const css = readFileSync(join(dossier, "maquettes.css"), "utf8");

const racine = css.match(/:root\s*\{([^}]*)\}/);
if (!racine) {
  console.error("ECHEC : bloc :root introuvable dans maquettes.css");
  process.exit(1);
}

const jetons = {};
for (const [, nom, valeur] of racine[1].matchAll(/--([a-z-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) {
  jetons[nom] = valeur;
}

function luminance(hex) {
  const [r, v, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * v + 0.0722 * b;
}

function rapport(a, b) {
  const [clair, sombre] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (clair + 0.05) / (sombre + 0.05);
}

let echecs = 0;

for (const [plan, fond, minimum, usage] of PAIRES) {
  if (!jetons[plan] || !jetons[fond]) {
    console.log(`ECHEC  jeton inconnu : ${plan} ou ${fond}`);
    echecs += 1;
    continue;
  }
  const valeur = rapport(jetons[plan], jetons[fond]);
  const verdict = valeur >= minimum ? "ok   " : "ECHEC";
  if (valeur < minimum) echecs += 1;
  console.log(
    `${verdict}  ${valeur.toFixed(2).padStart(5)}:1  (min ${minimum}:1)  ${plan} sur ${fond} : ${usage}`,
  );
}

// Une couleur ecrite hors de :root echappe au calcul : on la refuse.
const reste = css.replace(racine[0], "").replace(/\/\*[\s\S]*?\*\//g, "");
const enDur = reste.match(/#[0-9a-fA-F]{3,8}\b|\b(?:rgb|hsl|oklch)a?\(/g) || [];
if (enDur.length > 0) {
  console.log(`ECHEC  couleur ecrite hors de :root : ${[...new Set(enDur)].join(", ")}`);
  echecs += 1;
}

// Feuilles sans :root : aucune couleur en dur, aucun jeton inconnu.
for (const feuille of ["formulaires/formulaires.css"]) {
  const texte = readFileSync(join(dossier, feuille), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const durs = texte.match(/#[0-9a-fA-F]{3,8}\b|\b(?:rgb|hsl|oklch)a?\(/g) || [];
  if (durs.length > 0) {
    console.log(`ECHEC  ${feuille} : couleur ecrite en dur : ${[...new Set(durs)].join(", ")}`);
    echecs += 1;
  }
  const connus = new Set([...racine[1].matchAll(/--([a-z-]+)\s*:/g)].map(([, nom]) => nom));
  const inconnus = [...texte.matchAll(/var\(--([a-z-]+)/g)].map(([, nom]) => nom).filter((nom) => !connus.has(nom));
  if (inconnus.length > 0) {
    console.log(`ECHEC  ${feuille} : jeton inconnu : ${[...new Set(inconnus)].join(", ")}`);
    echecs += 1;
  }
  if (durs.length === 0 && inconnus.length === 0) console.log(`ok     ${feuille} : que des jetons connus`);
}

console.log(echecs === 0 ? "Contrastes : tout est vert" : `Contrastes : ${echecs} echec(s)`);
process.exit(echecs === 0 ? 0 : 1);
