import { configure } from "@testing-library/react";

// Réglage commun des tests du navigateur (T289). Sur un poste chargé
// (plusieurs sessions, la CI), une attente d'une seconde ne suffit pas
// toujours : un test juste devenait rouge par dépassement de délai.
configure({ asyncUtilTimeout: 5000 });
