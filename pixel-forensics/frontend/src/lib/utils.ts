import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
export function cn(...values: ClassValue[]) {
  return twMerge(clsx(values));
}
export const date = (s: string) => new Date(s).toLocaleString();
export const display = (n: unknown) =>
  typeof n === "number"
    ? String(+n.toFixed(5))
    : typeof n === "object"
      ? JSON.stringify(n)
      : String(n);
