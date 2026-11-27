import * as React from "react";
import { cn } from "@/lib/utils";

// Zone de texte de shadcn/ui, adaptée comme le champ (E-6) : texte de 1 rem,
// bord à 3:1, bord du refus quand aria-invalid.
function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "flex min-h-24 w-full min-w-0 rounded-md border border-input bg-card px-3 py-2 text-base text-foreground placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-60 aria-invalid:border-2 aria-invalid:border-refus",
        className,
      )}
      {...props}
    />
  );
}

export { Textarea };
