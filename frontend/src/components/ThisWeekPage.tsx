import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, fetchWeekSummary, type Theme, type WeekSummary } from "../lib/api";
import { addDays, browserTimeZone, formatLong, formatRange, plural, toIsoDate } from "../lib/dates";

// ---- Component --------------------------------------------------------------

type LoadState =
  | { status: "loading" }
  | { status: "ready"; summary: WeekSummary }
  | { status: "error"; error: ApiError };

const SLOW_LOAD_MS = 4000;

// A finished request remembers which week it answered, so "loading" is derived, never set.
type Settled = { key: string; state: LoadState };

export type ThisWeekPageProps = {
  getAccessToken: () => Promise<string | null>;
  onOpenEntry: (entryId: string) => void;
  canOpenEntry?: (entryId: string) => boolean;
  onSignInAgain: () => void;
  onNewJournal?: () => void;
  timeZone?: string;
  today?: Date;
};

export default function ThisWeekPage({
  getAccessToken,
  onOpenEntry,
  canOpenEntry = () => true,
  onSignInAgain,
  onNewJournal,
  timeZone = browserTimeZone(),
  today,
}: ThisWeekPageProps) {
  // The current week is the last 7 days, ending today. "Today" is fixed when the page opens.
  const [currentStart] = useState(() => addDays(toIsoDate(today ?? new Date()), -6));
  const [weekStart, setWeekStart] = useState(currentStart);
  const [reloadKey, setReloadKey] = useState(0);
  const [settled, setSettled] = useState<Settled | null>(null);

  const requestKey = `${weekStart}|${timeZone}|${reloadKey}`;
  const state: LoadState = settled?.key === requestKey ? settled.state : { status: "loading" };

  // Free hosting sleeps when idle; after a few seconds, say so instead of spinning silently.
  const [slowKey, setSlowKey] = useState<string | null>(null);
  const isSlow = state.status === "loading" && slowKey === requestKey;
  useEffect(() => {
    const timer = window.setTimeout(() => setSlowKey(requestKey), SLOW_LOAD_MS);
    return () => window.clearTimeout(timer);
  }, [requestKey]);

  // Keep the latest token getter without refetching every time the parent re-renders.
  const getTokenRef = useRef(getAccessToken);
  useEffect(() => {
    getTokenRef.current = getAccessToken;
  }, [getAccessToken]);

  const weekEnd = addDays(weekStart, 6);
  const isCurrentWeek = weekStart >= currentStart;

  useEffect(() => {
    const controller = new AbortController();
    const key = `${weekStart}|${timeZone}|${reloadKey}`;

    (async () => {
      try {
        const token = await getTokenRef.current();
        if (!token) throw new ApiError("unauthorized", "You are signed out.", 401);
        const summary = await fetchWeekSummary({ accessToken: token, start: weekStart, timeZone, signal: controller.signal });
        if (!controller.signal.aborted) setSettled({ key, state: { status: "ready", summary } });
      } catch (error) {
        if (controller.signal.aborted) return; // a newer week was requested
        const apiError = error instanceof ApiError ? error : new ApiError("server", "Something went wrong.");
        setSettled({ key, state: { status: "error", error: apiError } });
      }
    })();

    return () => controller.abort();
  }, [weekStart, timeZone, reloadKey]);

  const retry = useCallback(() => setReloadKey((key) => key + 1), []);

  return (
    <section className="memory-timeline-page this-week-page" aria-label="This week">
      <p className="eyebrow">A LOOK BACK</p>
      <div className="timeline-heading">
        <div>
          <h1>Your week, in your own words</h1>
          <p>What you wrote about, quoted back to you. Past Me reminds. It never decides.</p>
        </div>
      </div>

      <div className="writing-calendar week-panel">
        <div className="calendar-header">
          <button
            type="button"
            className="calendar-arrow"
            onClick={() => setWeekStart((start) => addDays(start, -7))}
            aria-label="Previous week"
          >
            ‹
          </button>
          <h2 aria-live="polite">{formatRange(weekStart, weekEnd)}</h2>
          <button
            type="button"
            className="calendar-arrow"
            onClick={() => setWeekStart((start) => addDays(start, 7))}
            disabled={isCurrentWeek}
            aria-label="Next week"
          >
            ›
          </button>
        </div>

        {state.status === "loading" && (
          <div className="week-status" role="status" aria-busy="true">
            <span className="week-spinner" aria-hidden="true" />
            Gathering your week…
            {isSlow && (
              <p className="week-slow">
                The server is waking up. Free hosting sleeps when no one has visited for a while, so the first
                load can take up to a minute.
              </p>
            )}
          </div>
        )}

        {state.status === "error" && (
          <WeekError error={state.error} onRetry={retry} onSignInAgain={onSignInAgain} />
        )}

        {state.status === "ready" && state.summary.entry_count === 0 && (
          <div className="week-status week-empty">
            <p className="week-empty-title">No journals dated this week.</p>
            <p>Older weeks are one tap away with the arrow on the left.</p>
            {onNewJournal && (
              <button type="button" className="secondary-button" onClick={onNewJournal}>
                ＋ New Journal
              </button>
            )}
          </div>
        )}

        {state.status === "ready" && state.summary.entry_count > 0 && (
          <div className="calendar-stats" aria-label="Week at a glance">
            <div className="calendar-stat">
              <span>Journals this week</span>
              <strong>{state.summary.entry_count}</strong>
            </div>
            <div className="calendar-stat">
              <span>Days you wrote</span>
              <strong>{state.summary.days_journaled}</strong>
            </div>
            <div className="calendar-stat">
              <span>Themes</span>
              <strong>{state.summary.themes.length}</strong>
            </div>
          </div>
        )}
      </div>

      {state.status === "ready" && state.summary.themes.length > 0 && (
        <div className="week-themes">
          {state.summary.themes.map((theme) => (
            <ThemeCard key={theme.entry_ids.join(",")} theme={theme} onOpenEntry={onOpenEntry} canOpenEntry={canOpenEntry} />
          ))}
        </div>
      )}
    </section>
  );
}

function WeekError({ error, onRetry, onSignInAgain }: { error: ApiError; onRetry: () => void; onSignInAgain: () => void }) {
  if (error.kind === "unauthorized") {
    return (
      <div className="week-status week-error" role="alert">
        <p className="week-empty-title">Your session has ended.</p>
        <p>Please sign in again to see your week.</p>
        <button type="button" className="secondary-button" onClick={onSignInAgain}>
          Sign in again
        </button>
      </div>
    );
  }

  const waking = error.kind === "server" && error.status !== undefined && [502, 503, 504].includes(error.status);
  const message =
    error.kind === "network"
      ? "Couldn't reach the Past Me server. Check that the backend is running, then try again."
      : waking
        ? "The server is still waking up. Give it a few seconds, then try again."
        : "Something went wrong while loading this week.";

  return (
    <div className="week-status week-error" role="alert">
      <p className="week-empty-title">This week couldn't load.</p>
      <p>{message}</p>
      <button type="button" className="secondary-button" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

function ThemeCard({
  theme,
  onOpenEntry,
  canOpenEntry,
}: {
  theme: Theme;
  onOpenEntry: (entryId: string) => void;
  canOpenEntry: (entryId: string) => boolean;
}) {
  const echo = theme.wrote_before;
  return (
    <article className="week-theme">
      <header className="week-theme-header">
        <h3>{theme.label}</h3>
        <span className="week-theme-count">{plural(theme.entry_count, "journal")}</span>
      </header>

      <blockquote className="week-quote">“{theme.quote.text}”</blockquote>
      <div className="week-quote-meta">
        <span>{formatLong(theme.quote.date)}</span>
        {canOpenEntry(theme.quote.entry_id) && (
          <button type="button" className="week-link" onClick={() => onOpenEntry(theme.quote.entry_id)}>
            Open journal ↗
          </button>
        )}
      </div>

      {echo && (
        <div className="week-echo">
          <p className="week-echo-label">You wrote about this before</p>
          <blockquote className="week-echo-quote">“{echo.text}”</blockquote>
          <div className="week-quote-meta">
            <span>
              {echo.title ? `${echo.title} · ` : ""}
              {formatLong(echo.date)}
            </span>
            {canOpenEntry(echo.entry_id) && (
              <button
                type="button"
                className="week-link"
                onClick={() => onOpenEntry(echo.entry_id)}
                aria-label={`Open journal from ${formatLong(echo.date)}`}
              >
                Open ↗
              </button>
            )}
          </div>
        </div>
      )}
    </article>
  );
}
