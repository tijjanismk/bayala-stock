import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { Icone, type NomIcone } from "@/components/Icone";
import { cn } from "@/lib/utils";

// Message d'état, d'après l'« alert » de shadcn/ui (E-1). L'état se dit en
// mots, la couleur le redouble (règle 7 de docs/interface.md, 1.4.1). Il se lit
// sans déplacer le focus (4.1.3) : « status » pour l'information et le succès,
// « alert » pour l'attention et le refus.
const alertVariants = cva(
  "flex items-start gap-3 rounded-md border border-current px-4 py-3.5 text-base",
  {
    variants: {
      variant: {
        information: "bg-bleu-pale text-bleu-fonce",
        succes: "bg-succes-fond text-succes",
        attention: "bg-attention-fond text-attention",
        refus: "bg-refus-fond text-refus",
      },
    },
    defaultVariants: { variant: "information" },
  },
);

const ICONES: Record<string, NomIcone> = {
  information: "chevron",
  succes: "coche",
  attention: "alerte",
  refus: "alerte",
};

function Alert({
  className,
  variant = "information",
  children,
  ...props
}: React.ComponentProps<"div"> & VariantProps<typeof alertVariants>) {
  // `variant={null}` vaut une information, comme `variant` absent.
  const ton = variant ?? "information";
  const role = ton === "attention" || ton === "refus" ? "alert" : "status";
  return (
    <div
      data-slot="alert"
      role={role}
      className={cn(alertVariants({ variant: ton }), className)}
      {...props}
    >
      <Icone nom={ICONES[ton]} className="mt-0.5" />
      <div className="min-w-0 space-y-1">{children}</div>
    </div>
  );
}

function AlertTitle({ className, ...props }: React.ComponentProps<"p">) {
  return (
    <p
      data-slot="alert-title"
      className={cn("font-bold", className)}
      {...props}
    />
  );
}

function AlertDescription({ className, ...props }: React.ComponentProps<"p">) {
  return <p data-slot="alert-description" className={className} {...props} />;
}

export { Alert, AlertDescription, AlertTitle };
