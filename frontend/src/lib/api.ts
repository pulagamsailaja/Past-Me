// Typed client for the Past Me API (the FastAPI backend).
// Every call sends the signed-in user's Supabase access token, so the API
// knows who is asking and can query Supabase as that user (RLS applies).

export type Quote = {
  entry_id: string;
  title: string | null;
  date: string; // YYYY-MM-DD, in the week's time zone
  text: string; // the user's own words
};

export type PastEcho = Quote & {
  similarity: number;
};

export type Theme = {
  label: string;
  entry_count: number;
  entry_ids: string[];
  quote: Quote;
  wrote_before: PastEcho | null;
};

export type WeekSummary = {
  start: string;
  end: string;
  timezone: string;
  entry_count: number;
  days_journaled: number;
  themes: Theme[];
};

export type ApiErrorKind = "unauthorized" | "network" | "invalid_request" | "server";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status?: number;

  constructor(kind: ApiErrorKind, message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
  }
}

export const API_URL: string = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

/**
 * Fire-and-forget ping so a sleeping free-tier server starts waking up early.
 * `no-cors` because the response is never read; only the request matters.
 */
export function wakeApi(baseUrl: string = API_URL): void {
  fetch(`${baseUrl}/health`, { mode: "no-cors" }).catch(() => {
    // Offline or blocked: the page will report it when it really needs the API.
  });
}

type WeekSummaryRequest = {
  accessToken: string;
  start: string; // YYYY-MM-DD
  timeZone: string; // IANA name, e.g. America/Chicago
  signal?: AbortSignal;
  baseUrl?: string;
};

export async function fetchWeekSummary({
  accessToken,
  start,
  timeZone,
  signal,
  baseUrl = API_URL,
}: WeekSummaryRequest): Promise<WeekSummary> {
  const url = new URL(`${baseUrl}/summary/week`);
  url.searchParams.set("start", start);
  url.searchParams.set("tz", timeZone);

  let response: Response;
  try {
    response = await fetch(url, {
      headers: { Authorization: `Bearer ${accessToken}` },
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    // fetch only rejects when no response arrived: server down, offline, or CORS refused.
    throw new ApiError("network", "Could not reach the Past Me server.");
  }

  if (response.status === 401) {
    throw new ApiError("unauthorized", "Your session has expired.", 401);
  }
  if (response.status === 422 || response.status === 400) {
    throw new ApiError("invalid_request", "The server did not accept that week.", response.status);
  }
  if (!response.ok) {
    throw new ApiError("server", `The server returned ${response.status}.`, response.status);
  }
  return (await response.json()) as WeekSummary;
}
