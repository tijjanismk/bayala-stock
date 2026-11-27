/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En développement, Vite transmet /api, /admin et /static à Django : un seul
// domaine, comme Caddy en production (T12). Ni CORS, ni réglage de cookie.
const django = "http://127.0.0.1:8000";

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
