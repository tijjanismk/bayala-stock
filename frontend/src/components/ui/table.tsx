import * as React from "react";
import { cn } from "@/lib/utils";

// Tableau de shadcn/ui, adapté (E-1) : il défile dans son cadre, jamais la
// page (1.4.10). Nommé par `aria-labelledby` (sa légende ou son titre), le
// cadre devient une région qu'on atteint au clavier pour le faire défiler ;
// sans nom, il reste un simple cadre, hors de l'ordre du focus.
// E-21 (porteur : « utiliser une ligne fine pour separer les collonnes de
// tables ») : un filet de 1 px entre deux cases voisines, couleur des traits
// décoratifs (`--border`), pour toutes les tables. Le cadre est un conteneur
// de requêtes : la table des lignes s'y replie quand il est étroit.
function Table({
  className,
  "aria-labelledby": nommePar,
  ...props
}: React.ComponentProps<"table">) {
  const region = nommePar
    ? { role: "region", "aria-labelledby": nommePar, tabIndex: 0 }
    : {};
  return (
    <div
      data-slot="table-container"
      {...region}
      className="@container relative w-full overflow-x-auto rounded-xl border bg-card"
    >
      <table
        data-slot="table"
        className={cn(
          "w-full caption-top border-collapse text-base [&_:is(th,td)+:is(th,td)]:border-l",
          className,
        )}
        {...props}
      />
    </div>
  );
}

function TableHeader({ className, ...props }: React.ComponentProps<"thead">) {
  return (
    <thead
      data-slot="table-header"
      className={cn("[&_tr]:border-b", className)}
      {...props}
    />
  );
}

function TableBody({ className, ...props }: React.ComponentProps<"tbody">) {
  return (
    <tbody
      data-slot="table-body"
      className={cn("[&_tr:last-child]:border-0", className)}
      {...props}
    />
  );
}

function TableRow({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr
      data-slot="table-row"
      className={cn("border-b hover:bg-accent", className)}
      {...props}
    />
  );
}

function TableHead({ className, ...props }: React.ComponentProps<"th">) {
  return (
    <th
      data-slot="table-head"
      scope="col"
      className={cn(
        "px-3 py-1.5 text-left align-bottom font-semibold whitespace-nowrap text-muted-foreground",
        className,
      )}
      {...props}
    />
  );
}

function TableCell({ className, ...props }: React.ComponentProps<"td">) {
  return (
    <td
      data-slot="table-cell"
      className={cn("px-3 py-1.5 align-top", className)}
      {...props}
    />
  );
}

function TableCaption({
  className,
  ...props
}: React.ComponentProps<"caption">) {
  return (
    <caption
      data-slot="table-caption"
      className={cn("px-3 py-1.5 text-left font-semibold", className)}
      {...props}
    />
  );
}

export {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
};
