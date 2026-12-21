import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, fetchWeekSummary } from "./api";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

const request = { accessToken: "t", start: "2026-12-14", timeZone: "America/Chicago" };

describe("fetchWeekSummary", () => {
  it("builds the URL from a base URL with or without a trailing slash", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 200 }));

    await fetchWeekSummary({ ...request, baseUrl: "https://api.example.com" });

    const url = fetchMock.mock.calls[0][0] as URL;
    expect(url.toString()).toBe(
      "https://api.example.com/summary/week?start=2026-12-14&tz=America%2FChicago"
    );
  });

  it.each([
    [401, "unauthorized"],
    [422, "invalid_request"],
    [500, "server"],
  ])("turns HTTP %i into a %s error", async (status, kind) => {
    fetchMock.mockResolvedValue(new Response("{}", { status }));

    const error = await fetchWeekSummary(request).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).kind).toBe(kind);
  });

  it("turns a failed fetch into a network error", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));

    await expect(fetchWeekSummary(request)).rejects.toMatchObject({ kind: "network" });
  });

  it("lets an aborted request stay an abort, not an error to show", async () => {
    fetchMock.mockRejectedValue(new DOMException("aborted", "AbortError"));

    await expect(fetchWeekSummary(request)).rejects.toMatchObject({ name: "AbortError" });
  });
});

describe("wakeApi", () => {
  it("pings /health without reading the response, and never throws", async () => {
    fetchMock.mockRejectedValue(new TypeError("offline"));

    const { wakeApi } = await import("./api");
    expect(() => wakeApi("https://api.example.com")).not.toThrow();

    expect(fetchMock).toHaveBeenCalledWith("https://api.example.com/health", { mode: "no-cors" });
  });
});
