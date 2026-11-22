import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Assemble des classes Tailwind sans doublon (convention de shadcn/ui). */
export function cn(...entrees: ClassValue[]) {
  return twMerge(clsx(entrees));
}
