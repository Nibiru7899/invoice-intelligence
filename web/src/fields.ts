import type { Entity } from "./types";

/** Which receipt "field group" each model entity category belongs to. */
export const CAT_FIELD: Record<string, string> = {
  "sub_total.subtotal_price": "subtotal",
  "sub_total.discount_price": "discount",
  "sub_total.service_price": "service",
  "sub_total.othersvc_price": "othersvc",
  "sub_total.tax_price": "tax",
  "total.total_price": "total",
  "total.cashprice": "payment",
  "total.changeprice": "payment",
  "total.creditcardprice": "payment",
  "total.emoneyprice": "payment",
  "menu.price": "items",
  "menu.unitprice": "items",
  "menu.cnt": "items",
  "menu.discountprice": "items",
};

/** Which fields each gate check ties together (to mark them verified or at fault). */
export const CHECK_FIELDS: Record<string, string[]> = {
  C1: ["items"],
  C2: ["items", "subtotal"],
  C3: ["subtotal", "discount", "service", "tax", "total"],
  C4: ["items", "discount", "service", "tax", "total"],
  C5: ["total", "payment"],
  C6: ["claimed"], // the receipt total is the reference; only the claim is at fault
};

/** Money field on the receipt -> the group used by explanations and the overlay. */
export const GROUP_OF: Record<string, string> = {
  subtotal: "subtotal",
  discount: "discount",
  service: "service",
  othersvc: "othersvc",
  tax: "tax",
  total: "total",
  cash: "payment",
  change: "payment",
  card: "payment",
  emoney: "payment",
  claimed: "claimed",
};

export const entityField = (e: Entity): string | null => CAT_FIELD[e.cat] ?? null;

const digits = (s: string) => s.replace(/[^\d]/g, "");

/** Does this entity's text spell the given whole-rupiah value? (For hover linking only.) */
export const entityHasValue = (e: Entity, value: number | null | undefined): boolean =>
  value !== null && value !== undefined && digits(e.text) === String(value);

export interface Suggestion {
  field: "subtotal" | "total" | "claimed";
  value: number;
}

/** The figure a derived check points to, if this group has one
 * (C2 -> subtotal, C3/C4 -> total, C6 -> claimed = the receipt total). */
export function suggestionFor(
  explanations: { code: string; expected: number | null }[],
  group: string,
): Suggestion | null {
  for (const e of explanations) {
    if (e.expected === null) continue;
    if (e.code === "C2" && group === "subtotal") return { field: "subtotal", value: e.expected };
    if ((e.code === "C3" || e.code === "C4") && group === "total")
      return { field: "total", value: e.expected };
    if (e.code === "C6" && group === "claimed") return { field: "claimed", value: e.expected };
  }
  return null;
}

/** The single suggestion the U key applies: the first one, in tape order. */
export function firstSuggestion(
  explanations: { code: string; expected: number | null }[],
  current: { subtotal: number | null; total: number | null; claimed?: number | null },
): Suggestion | null {
  for (const group of ["subtotal", "total", "claimed"] as const) {
    const s = suggestionFor(explanations, group);
    if (s && s.value !== (current[group] ?? null)) return s;
  }
  return null;
}
