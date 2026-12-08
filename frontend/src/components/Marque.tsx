import { cn } from "@/lib/utils";

/** Marque commune à l'application et à l'administration, décorative. */
export function Marque({
  className = "size-9 shrink-0",
}: {
  className?: string;
}) {
  return (
    <img
      src="/static/bayala/marque-cerf.png"
      alt=""
      width={36}
      height={36}
      className={cn("marque-bayala", className)}
    />
  );
}
