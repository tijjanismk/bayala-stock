import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "@/App";
import "@/index.css";

const racine = document.getElementById("racine");
if (!racine) throw new Error("Élément #racine absent de index.html");

const clientRequetes = new QueryClient();

createRoot(racine).render(
  <StrictMode>
    <QueryClientProvider client={clientRequetes}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
