/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En développement, Vite transmet /api, /admin et /static à Django : un seul
// domaine, comme Caddy en production (T12). Ni CORS, ni réglage de cookie.
// `changeOrigin: false` garde l'en-tête Host du navigateur : sans lui, Django
// compare l'origine `localhost:5173` à `127.0.0.1:8000` et refuse tout ce qui
// écrit (contrôle CSRF de l'origine, T293). Écrit en toutes lettres : Vite met
// `true` quand la cible est donnée comme une simple chaîne.
const django = { target: "http://127.0.0.1:8000", changeOrigin: false };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "src") },
  },
  server: {
    proxy: {
      "/api": django,
      "/admin": django,
      "/static": django,
    },
  },
  test: {
    environment: "jsdom",
    // Délais larges : un poste chargé ne doit pas rendre un test rouge (T289).
    testTimeout: 20_000,
    setupFiles: ["src/reglageDesTests.ts"],
  },
});
