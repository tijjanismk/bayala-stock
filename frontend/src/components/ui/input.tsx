import * as React from "react";
import { cn } from "@/lib/utils";

// Champ de shadcn/ui, adapté (E-1) : 44 px, texte de 1 rem (pas de zoom forcé
// sur téléphone), bord à 3:1, bord du refus quand aria-invalid.
function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "flex min-h-11 w-full min-w-0 rounded-md border border-input bg-card px-3 py-2 text-base text-foreground placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-60 aria-invalid:border-2 aria-invalid:border-refus",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
