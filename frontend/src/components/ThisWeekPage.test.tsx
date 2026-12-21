import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WeekSummary } from "../lib/api";
import ThisWeekPage from "./ThisWeekPage";

// Sunday 20 December 2026, local time: the current week is Dec 14 – Dec 20.
const TODAY = new Date(2026, 11, 20, 15, 0);
const TZ = "America/Chicago";

const EMPTY_WEEK: WeekSummary = {
  start: "2026-12-14",
  end: "2026-12-20",
  timezone: TZ,
  entry_count: 0,
  days_journaled: 0,
  themes: [],
};

const NORMAL_WEEK: WeekSummary = {
  start: "2026-12-14",
  end: "2026-12-20",
  timezone: TZ,
  entry_count: 3,
  days_journaled: 2,
  themes: [
    {
      label: "Docker day",
      entry_count: 2,
      entry_ids: ["w1", "w2"],
      quote: { entry_id: "w1", title: "Docker day", date: "2026-12-15", text: "Docker finally built." },
      wrote_before: {
        entry_id: "old1",
        title: "First commit",
        date: "2026-09-16",
        text: "Started building Past Me today.",
        similarity: 0.62,
      },
    },
    {
      label: "Call home",
      entry_count: 1,
      entry_ids: ["f1"],
      quote: { entry_id: "f1", title: "Call home", date: "2026-12-17", text: "Called Amma tonight." },
      wrote_before: null,
    },
  ],
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const fetchMock = vi.fn<typeof fetch>();

function renderPage(overrides: Partial<Parameters<typeof ThisWeekPage>[0]> = {}) {
  const props = {
    getAccessToken: vi.fn(async () => "token-for-a"),
    onOpenEntry: vi.fn(),
    onSignInAgain: vi.fn(),
    timeZone: TZ,
    today: TODAY,
    ...overrides,
  };
  render(<ThisWeekPage {...props} />);
  return props;
}

function requestedUrl(call = 0): URL {
  return fetchMock.mock.calls[call][0] as URL;
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

describe("ThisWeekPage", () => {
  it("shows a loading state, then the week's counts, themes and quotes", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(NORMAL_WEEK));

    renderPage();

    expect(screen.getByRole("status")).toHaveTextContent("Gathering your week");
    expect(await screen.findByRole("heading", { name: "Docker day" })).toBeInTheDocument();

    const glance = screen.getByLabelText("Week at a glance");
    expect(glance).toHaveTextContent("Journals this week3");
    expect(glance).toHaveTextContent("Days you wrote2");
    expect(glance).toHaveTextContent("Themes2");

    expect(screen.getByText("“Docker finally built.”")).toBeInTheDocument();
    expect(screen.getByText("2 journals")).toBeInTheDocument();
    expect(screen.getByText("1 journal")).toBeInTheDocument();
    expect(screen.getByText("You wrote about this before")).toBeInTheDocument();
    expect(screen.getByText("First commit · September 16, 2026")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Dec 14 – Dec 20, 2026" })).toBeInTheDocument();
  });

  it("sends the user's token, the week start and their time zone", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(EMPTY_WEEK));

    renderPage();
    await screen.findByText("No journals dated this week.");

    const url = requestedUrl();
    expect(url.pathname).toBe("/summary/week");
    expect(url.searchParams.get("start")).toBe("2026-12-14");
    expect(url.searchParams.get("tz")).toBe(TZ);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.headers).toEqual({ Authorization: "Bearer token-for-a" });
  });

  it("shows a calm empty state for a week with no journals", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(EMPTY_WEEK));
    const onNewJournal = vi.fn();

    renderPage({ onNewJournal });

    expect(await screen.findByText("No journals dated this week.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Week at a glance")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /New Journal/ }));
    expect(onNewJournal).toHaveBeenCalledOnce();
  });

  it("asks the user to sign in again when the API says 401", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Invalid or expired token" }, 401));

    const props = renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("Your session has ended.");
    await userEvent.click(screen.getByRole("button", { name: "Sign in again" }));
    expect(props.onSignInAgain).toHaveBeenCalledOnce();
  });

  it("treats a missing session as signed out without calling the API", async () => {
    renderPage({ getAccessToken: vi.fn(async () => null) });

    expect(await screen.findByRole("alert")).toHaveTextContent("Your session has ended.");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("explains a network error and recovers on retry", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    fetchMock.mockResolvedValueOnce(jsonResponse(NORMAL_WEEK));

    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach the Past Me server");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Docker day" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("shows a generic error for a server failure", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "boom" }, 500));

    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong while loading this week.");
  });

  it("moves between weeks and never past the current one", async () => {
    fetchMock.mockImplementation(async () => jsonResponse(EMPTY_WEEK));

    renderPage();
    await screen.findByText("No journals dated this week.");

    const next = screen.getByRole("button", { name: "Next week" });
    expect(next).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Previous week" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(requestedUrl(1).searchParams.get("start")).toBe("2026-12-07");
    expect(screen.getByRole("heading", { name: "Dec 7 – Dec 13, 2026" })).toBeInTheDocument();
    expect(next).toBeEnabled();

    await userEvent.click(next);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    expect(requestedUrl(2).searchParams.get("start")).toBe("2026-12-14");
    expect(next).toBeDisabled();
  });

  it("opens the quoted entry and the older related entry", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(NORMAL_WEEK));

    const props = renderPage();
    await screen.findByRole("heading", { name: "Docker day" });

    await userEvent.click(screen.getAllByRole("button", { name: "Open journal ↗" })[0]);
    await userEvent.click(screen.getByRole("button", { name: "Open journal from September 16, 2026" }));

    expect(props.onOpenEntry).toHaveBeenNthCalledWith(1, "w1");
    expect(props.onOpenEntry).toHaveBeenNthCalledWith(2, "old1");
  });

  it("hides the open link for entries the app hasn't loaded", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(NORMAL_WEEK));

    renderPage({ canOpenEntry: (id) => id !== "old1" });
    await screen.findByRole("heading", { name: "Docker day" });

    expect(screen.queryByRole("button", { name: /September 16, 2026/ })).not.toBeInTheDocument();
    expect(screen.getByText("First commit · September 16, 2026")).toBeInTheDocument();
  });
});

describe("ThisWeekPage on a sleeping server", () => {
  it("explains a slow first load after a few seconds", async () => {
    vi.useFakeTimers();
    try {
      fetchMock.mockImplementation(() => new Promise<Response>(() => {})); // never answers
      renderPage();

      expect(screen.queryByText(/The server is waking up/)).not.toBeInTheDocument();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4000);
      });
      expect(screen.getByText(/The server is waking up/)).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("says the server is still waking on a 503", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "starting" }, 503));

    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("The server is still waking up.");
  });
});
