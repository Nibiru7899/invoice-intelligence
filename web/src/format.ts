const nf = new Intl.NumberFormat("en-US");

/** 52000 -> "Rp 52,000"; negatives keep the sign. */
export function rp(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return n < 0 ? `-Rp ${nf.format(-n)}` : `Rp ${nf.format(n)}`;
}

export const num = (n: number | null | undefined): string =>
  n === null || n === undefined ? "" : nf.format(n);

/** Parse what a person typed ("52,000", "52.000", " 52000 ") into whole rupiah, or null. */
export function parseTyped(s: string): number | null {
  const digits = s.replace(/[^\d]/g, "");
  return digits === "" ? null : Number.parseInt(digits, 10);
}

export function relTime(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24);
  return d === 1 ? "yesterday" : `${d} days ago`;
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${nf.format(n)} ${n === 1 ? one : many}`;
}
