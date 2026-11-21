export type Status = "NEEDS_REVIEW" | "AUTO_APPROVED" | "APPROVED";

export interface LineItem {
  nm: string | null;
  cnt: number | null;
  unitprice: number | null;
  price: number | null;
  discountprice: number | null;
  subs: LineItem[];
}

export type MoneyField =
  | "subtotal"
  | "discount"
  | "service"
  | "othersvc"
  | "tax"
  | "total"
  | "cash"
  | "change"
  | "card"
  | "emoney";

export interface Receipt {
  doc_id: string;
  items: LineItem[];
  void_items: LineItem[];
  subtotal: number | null;
  discount: number | null;
  service: number | null;
  othersvc: number | null;
  tax: number | null;
  total: number | null;
  cash: number | null;
  change: number | null;
  card: number | null;
  emoney: number | null;
  /** What the employee says they paid, in whole rupiah; null when this isn't an expense claim. */
  claimed?: number | null;
  confidences: Record<string, number>;
}

export interface Explanation {
  code: string;
  headline: string;
  hint: string;
  fields: string[];
  expected: number | null;
  got: number | null;
  difference: number | null;
}

export interface CheckResult {
  name: "C1" | "C2" | "C3" | "C4" | "C5" | "C6";
  status: "pass" | "fail" | "na";
  variant: string | null;
  expected: number | null;
  got: number | null;
}

export interface Gate {
  decision: "AUTO_APPROVED" | "NEEDS_REVIEW";
  checks: CheckResult[];
  reasons: string[];
}

export interface Summary {
  doc_id: string;
  status: Status;
  created_at: string;
  updated_at: string;
  total: number | null;
  /** Amount claimed, whole rupiah; null when this isn't an expense claim. */
  claimed: number | null;
  /** claimed - total, whole rupiah; null when either is missing. */
  claim_gap: number | null;
  /** Who is claiming (name or employee ID), if this is an expense claim. */
  submitter: string | null;
  /** What the expense was for, if given. */
  purpose: string | null;
  first_item: string | null;
  item_count: number;
  corrected: boolean;
  explanations: Explanation[];
}

export interface Entity {
  cat: string;
  text: string;
  conf: number;
  box: [number, number, number, number]; // 0..1000 of the photo
}

export interface Detail extends Summary {
  receipt: Receipt;
  gate: Gate;
  entities: Entity[];
  model_version: string;
}

export interface Stats {
  counts: Record<Status, number>;
  total: number;
  held: number;
  in_ledger: number;
  auto_approval_rate: number | null;
  corrections_saved: number;
  can_process_uploads: boolean;
  demo_data: boolean;
}

export interface CheckResponse {
  gate: Gate;
  explanations: Explanation[];
}
