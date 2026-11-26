// Coque commune des maquettes (E-0) : en-tete, menu selon le role, tiroir,
// dialogues. Rien d'autre : aucune regle metier, aucun calcul de quantite.
// Une page declare <body class="coque" data-page="livrer" data-role="magasin">.

const ROLES = {
  magasin: { nom: "Awa Diarra", fonction: "Gestionnaire de magasin", site: "Magasin Médine" },
  depot: { nom: "Ibrahim Coulibaly", fonction: "Gestionnaire de dépôt", site: "Dépôt Médine 1" },
  chef: { nom: "Moussa Keïta", fonction: "Chef", site: "Magasin Médine" },
};

// [page, texte, lien, icone, roles (absent = tous)]
const VENTE = ["magasin", "chef"];
const MENU = [
  [null, [["accueil", "Accueil", "accueil.html", "accueil"]]],
  [
    "Commandes",
    [
      ["commande-nouvelle", "Nouvelle commande", "commande-nouvelle.html", "commande", VENTE],
      ["livrer", "Livrer", "livrer.html", "livrer", VENTE],
      ["retours", "Retours", "retours.html", "retour", VENTE],
    ],
  ],
  [
    "Marchandise",
    [
      ["stock", "Stock", "stock.html", "stock"],
      ["entree", "Entrée", "entree.html", "entree"],
      ["envoyer", "Envoyer un transfert", "transfert-envoi.html", "envoyer"],
      ["recevoir", "Recevoir un transfert", "transferts-arrivees.html", "recevoir"],
      ["correction", "Correction", "correction.html", "correction", ["chef"]],
    ],
  ],
  [
    "Référentiels",
    [
      ["articles", "Articles", "articles.html", "article"],
      ["clients", "Clients", "clients.html", "client", VENTE],
    ],
  ],
  ["Rapports", [["rapports", "Rapports", "rapports.html", "rapport"]]],
];

const ICONES = {
  menu: "M4 7h16M4 12h16M4 17h16",
  accueil: "M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z",
  commande: "M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM14 3v5h5M9.5 14.5h5M12 12v5",
  livrer: "M2 6h11v10H2zM13 9h4l4 4v3h-8zM6.5 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  retour: "M9 5l-5 5 5 5M4 10h11a5 5 0 0 1 0 10h-3",
  entree: "M12 3v11M7.5 9.5L12 14l4.5-4.5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
  envoyer: "M3 7h8v10H3zM13 12h8M17.5 8.5L21 12l-3.5 3.5",
  recevoir: "M13 7h8v10h-8zM2 12h8M6.5 8.5L10 12l-3.5 3.5",
  stock: "M3 13h8v8H3zM13 13h8v8h-8zM8 3h8v8H8z",
  article: "M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9zM7.5 7.5h.01",
  client: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0",
  rapport: "M5 20V10M12 20V4M19 20v-7M3 20h18",
  correction: "M4 8h6M7 5v6M14 17h6M18 5L6 19",
  audit: "M6 3h12v18H6zM9 8h6M9 12h6M9 16h3",
  recherche: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4",
  site: "M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  fermer: "M6 6l12 12M18 6L6 18",
  alerte: "M12 4l9 16H3zM12 10v4M12 17h.01",
  coche: "M5 12.5l4.5 4.5L19 7.5",
  chevron: "M9 6l6 6-6 6",
  sortir: "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
};

function icone(nom) {
  return `<svg class="icone" aria-hidden="true"><use href="#i-${nom}"></use></svg>`;
}

const MARQUE = `<svg class="marque" viewBox="0 0 32 32" aria-hidden="true">
  <rect width="32" height="32" rx="8" fill="var(--bleu)"></rect>
  <path d="M8 21h16M8 16h16M12 11h8" stroke="var(--blanc)" stroke-width="2.6" stroke-linecap="round"></path>
  <circle cx="24" cy="9" r="3" fill="var(--ocre)"></circle>
</svg>`;

function poserIcones() {
  const symboles = Object.entries(ICONES)
    .map(([nom, trace]) => `<symbol id="i-${nom}" viewBox="0 0 24 24"><path d="${trace}"></path></symbol>`)
    .join("");
  document.body.insertAdjacentHTML(
    "afterbegin",
    `<svg width="0" height="0" style="position:absolute" aria-hidden="true">${symboles}</svg>`,
  );
}

function poserCoque() {
  const page = document.body.dataset.page;
  const cle = document.body.dataset.role || "magasin";
  const role = ROLES[cle];
  const accueil = { magasin: "accueil.html", depot: "accueil-depot.html", chef: "accueil-chef.html" }[cle];
  const autre = cle === "depot" ? "Magasin Médine" : "Dépôt Médine 1";
  const groupes = MENU.map(([titre, liens]) => {
    const visibles = liens.filter(([, , , , roles]) => !roles || roles.includes(cle));
    const items = visibles
      .map(
        ([id, texte, lien, nom]) =>
          `<li><a href="${id === "accueil" ? accueil : lien}"${id === page ? ' aria-current="page"' : ""}>${icone(nom)}${texte}</a></li>`,
      )
      .join("");
    if (!items) return "";
    return (titre ? `<p class="menu__groupe">${titre}</p>` : "") + `<ul>${items}</ul>`;
  }).join("");

  document.body.insertAdjacentHTML(
    "afterbegin",
    `<a class="evitement" href="#contenu">Aller au contenu</a>
    <header class="entete">
      <button type="button" class="entete__menu" aria-label="Menu" aria-expanded="false" aria-controls="menu">
        ${icone("menu")}
      </button>
      <a class="entete__marque" href="${accueil}" aria-label="Bayala Stock, accueil">${MARQUE}<span>Bayala Stock</span></a>
      <button type="button" class="entete__site" data-ouvre="dialogue-site">
        ${icone("site")}<span><span class="visuellement-cache">Site courant : </span>${role.site}</span>
      </button>
      <p class="entete__compte"><strong>${role.nom}</strong><br><span class="discret">${role.fonction}</span></p>
    </header>
    <nav id="menu" class="menu" aria-label="Menu principal">
      <div class="menu__haut">
        <a class="entete__marque" href="${accueil}" aria-label="Bayala Stock, accueil">${MARQUE}<span style="display:inline">Bayala Stock</span></a>
        <button type="button" class="menu__fermer" aria-label="Fermer le menu">${icone("fermer")}</button>
      </div>
      ${groupes}
      <div class="menu__compte">
        <p>${role.nom}</p>
        <p class="discret">${role.fonction}</p>
        <ul><li><a href="connexion.html">${icone("sortir")}Se déconnecter</a></li></ul>
      </div>
    </nav>
    <div class="voile"></div>
    <dialog id="dialogue-site" aria-labelledby="titre-site">
      <h2 id="titre-site">Changer de site</h2>
      <p class="discret">Vos gestes s'enregistrent sur le site choisi.</p>
      <ul class="liste">
        <li><a href="${accueil}"><span class="liste__titre">${role.site}</span><span class="liste__detail">Site courant</span></a></li>
        <li><a href="${accueil}"><span class="liste__titre">${autre}</span><span class="liste__detail">Autre site autorisé</span></a></li>
      </ul>
      <div class="actions"><button type="button" class="bouton" data-ferme>Garder ${role.site}</button></div>
    </dialog>`,
  );

  // Le fil d'Ariane ramene a l'accueil du role de la page.
  document.querySelectorAll('.fil a[href="accueil.html"]').forEach((lien) => lien.setAttribute("href", accueil));

  const bouton = document.querySelector(".entete__menu");
  const fermer = document.querySelector(".menu__fermer");
  const basculer = (ouvert) => {
    document.body.classList.toggle("menu-ouvert", ouvert);
    bouton.setAttribute("aria-expanded", String(ouvert));
    (ouvert ? fermer : bouton).focus();
  };
  bouton.addEventListener("click", () => basculer(true));
  fermer.addEventListener("click", () => basculer(false));
  document.querySelector(".voile").addEventListener("click", () => basculer(false));
  document.addEventListener("keydown", (evenement) => {
    if (evenement.key === "Escape" && document.body.classList.contains("menu-ouvert")) basculer(false);
  });
}

function brancherDialogues() {
  document.querySelectorAll("[data-ouvre]").forEach((declencheur) => {
    declencheur.addEventListener("click", () => document.getElementById(declencheur.dataset.ouvre).showModal());
  });
  document.querySelectorAll("dialog [data-ferme]").forEach((bouton) => {
    bouton.addEventListener("click", () => bouton.closest("dialog").close());
  });
}

poserIcones();
if (document.body.classList.contains("coque")) poserCoque();
brancherDialogues();
