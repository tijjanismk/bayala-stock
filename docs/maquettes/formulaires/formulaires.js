// Maquettes des formulaires (E-21) : charge apres ../maquettes.js. Cinq choses,
// et rien d'autre : remettre la coque d'aplomb depuis ce sous-dossier, basculer
// les etats de demonstration, copier une piece dans un cadre de 320 px,
// ecrire le nom du fichier choisi, afficher ou masquer le mot de passe.
// Aucune regle metier : rien ne compare, rien n'additionne.

// Pages de ce dossier qui remplacent une page du dossier parent dans le menu.
const ICI = {
  "commande-nouvelle.html": "commande.html",
  "entree.html": "entree.html",
  "articles.html": "liste.html",
  "correction.html": "correction.html",
  "transfert-envoi.html": "envoi.html",
};

function corrigerCoque() {
  if (!document.body.classList.contains("coque")) return;
  document.querySelectorAll(".menu a, .entete__marque, #dialogue-site a").forEach((lien) => {
    const cible = lien.getAttribute("href");
    lien.setAttribute("href", ICI[cible] || `../${cible}`);
  });
  const site = document.body.dataset.site;
  const autre = document.body.dataset.autreSite;
  if (!site) return;
  const courant = document.querySelector(".entete__site > span");
  if (courant) courant.lastChild.textContent = site;
  const titres = document.querySelectorAll("#dialogue-site .liste__titre");
  if (titres[0]) titres[0].textContent = site;
  if (titres[1] && autre) titres[1].textContent = autre;
  const garder = document.querySelector("#dialogue-site [data-ferme]");
  if (garder) garder.textContent = `Garder ${site}`;
}

// <body data-etat="b"> ; un bouton data-bascule="etat:d" change la valeur ;
// un element data-si="etat:a etat:b" ne se montre que pour ces valeurs.
function appliquerEtats() {
  const vaut = (couple) => {
    const [groupe, valeur] = couple.split(":");
    return document.body.dataset[groupe] === valeur;
  };
  document.querySelectorAll("[data-si]").forEach((element) => {
    element.hidden = !element.dataset.si.split(" ").some(vaut);
  });
  document.querySelectorAll(".note-maquette [data-bascule]").forEach((bouton) => {
    bouton.setAttribute("aria-pressed", String(vaut(bouton.dataset.bascule)));
  });
}

function brancherEtats() {
  // L'adresse peut fixer un etat : commande.html?etat=d
  for (const [groupe, valeur] of new URLSearchParams(location.search)) {
    document.body.dataset[groupe] = valeur;
    // Un bouton radio qui porte cet etat se coche avec lui.
    const radio = document.querySelector(`input[type="radio"][data-bascule="${groupe}:${valeur}"]`);
    if (radio) radio.checked = true;
  }
  document.querySelectorAll("[data-bascule]").forEach((bouton) => {
    bouton.addEventListener("click", () => {
      const [groupe, valeur] = bouton.dataset.bascule.split(":");
      document.body.dataset[groupe] = valeur;
      appliquerEtats();
    });
  });
  appliquerEtats();
}

// Un lien du bandeau d'erreurs pose le focus sur le champ fautif.
function brancherBandeau() {
  document.addEventListener("click", (evenement) => {
    const lien = evenement.target.closest('.bandeau a[href^="#"]');
    if (!lien) return;
    const cible = document.getElementById(lien.hash.slice(1));
    if (!cible) return;
    evenement.preventDefault();
    cible.scrollIntoView({ block: "center" });
    cible.focus();
  });
}

// <div data-copie="id"> recoit une copie de l'element, identifiants suffixes.
const RENVOIS = ["id", "for", "name", "aria-describedby", "aria-labelledby", "aria-controls"];

function poserCopies() {
  document.querySelectorAll("[data-copie]").forEach((cadre) => {
    const copie = document.getElementById(cadre.dataset.copie).cloneNode(true);
    const elements = [copie, ...copie.querySelectorAll("*")];
    // Un renvoi vers un element reste hors de la copie (un titre) ne change pas.
    const dedans = new Set(elements.flatMap((element) => [element.id, element.getAttribute("name")]).filter(Boolean));
    elements.forEach((element) => {
      RENVOIS.forEach((attribut) => {
        if (!element.hasAttribute(attribut)) return;
        const valeurs = element.getAttribute(attribut).split(" ");
        element.setAttribute(attribut, valeurs.map((valeur) => (dedans.has(valeur) ? `${valeur}-copie` : valeur)).join(" "));
      });
    });
    cadre.append(copie);
  });
}

// Le nom du fichier choisi s'ecrit sur sa propre ligne ; rien n'est envoye.
function brancherFichiers() {
  document.querySelectorAll("[data-nom-fichier]").forEach((champ) => {
    champ.addEventListener("change", () => {
      const fichier = champ.files[0];
      if (fichier) document.getElementById(champ.dataset.nomFichier).textContent = fichier.name;
    });
  });
}

// « Afficher » montre le mot de passe et devient « Masquer ».
function brancherAfficher() {
  document.querySelectorAll("[data-affiche]").forEach((bouton) => {
    bouton.addEventListener("click", () => {
      const champ = document.getElementById(bouton.dataset.affiche);
      const montre = champ.type === "password";
      champ.type = montre ? "text" : "password";
      bouton.textContent = montre ? "Masquer" : "Afficher";
      bouton.setAttribute("aria-pressed", String(montre));
    });
  });
}

corrigerCoque();
brancherFichiers();
brancherAfficher();
poserCopies();
brancherEtats();
brancherBandeau();
