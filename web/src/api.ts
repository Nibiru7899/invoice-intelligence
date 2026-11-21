import type { CheckResponse, Detail, Receipt, Stats, Summary } from "./types";

/** An error whose message is already plain words for the person at the desk. */
export class ApiError extends Error {}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError("Can't reach the receipt server. Check that it is running, then try again.");
  }
  if (!res.ok) {
    let detail = "Something went wrong on the server. Try again in a moment.";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* keep the generic line */
    }
    throw new ApiError(detail);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  stats: () => call<Stats>("/api/stats"),
  held: () => call<Summary[]>("/api/receipts?status=NEEDS_REVIEW"),
  ledger: () => call<Summary[]>("/api/ledger"),
  receipt: (id: string) => call<Detail>(`/api/receipts/${encodeURIComponent(id)}`),
  check: (id: string, r: Receipt) =>
    call<CheckResponse>(`/api/receipts/${encodeURIComponent(id)}/check`, json(r)),
  approve: (id: string, r: Receipt) =>
    call<Detail>(`/api/receipts/${encodeURIComponent(id)}/approve`, json(r)),
  /** `claimed` is whole rupiah (an integer). Each optional field is sent only when set. */
  upload: (
    file: File,
    claimed?: number | null,
    who?: { submitter?: string | null; purpose?: string | null },
  ) => {
    const form = new FormData();
    form.append("file", file);
    if (claimed !== null && claimed !== undefined && Number.isSafeInteger(claimed))
      form.append("claimed", String(claimed));
    const submitter = who?.submitter?.trim();
    if (submitter) form.append("submitter", submitter);
    const purpose = who?.purpose?.trim();
    if (purpose) form.append("purpose", purpose);
    return call<{ doc_id: string; duplicate: boolean; status: string }>("/api/upload", {
      method: "POST",
      body: form,
    });
  },
};

/** Every posted receipt as a CSV file. */
export const ledgerCsvUrl = "/api/ledger.csv";

export const imageUrl =(id: string, width = 0) =>
  `/api/receipts/${encodeURIComponent(id)}/image${width ? `?w=${width}` : ""}`;
