import { useEffect, useState } from "react";
import type { State } from "./types";

export type Connection = "connecting" | "live" | "reconnecting" | "login";

interface SessionInfo {
  password_required: boolean;
  logged_in: boolean;
}

async function needsLogin(): Promise<boolean> {
  try {
    const info: SessionInfo = await fetch("/api/v1/session").then((r) => r.json());
    return info.password_required && !info.logged_in;
  } catch {
    return false; // server unreachable; keep trying the stream
  }
}

/** Live state from the server-sent event stream, with reconnects and the login check. */
export function useLiveState() {
  const [state, setState] = useState<State | null>(null);
  const [connection, setConnection] = useState<Connection>("connecting");
  const [clockOffset, setClockOffset] = useState(0); // server time minus browser time
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let source: EventSource | null = null;
    let retryTimer: number | undefined;
    let stopped = false;

    (async () => {
      if (await needsLogin()) {
        if (!stopped) setConnection("login");
        return;
      }
      if (stopped) return;
      source = new EventSource("/api/v1/stream");
      source.onmessage = (message) => {
        const next: State = JSON.parse(message.data);
        setState(next);
        setClockOffset(Date.parse(next.now) - Date.now());
        setConnection("live");
      };
      source.onerror = async () => {
        setConnection("reconnecting");
        if (await needsLogin()) {
          source?.close();
          if (!stopped) setConnection("login");
        } else if (source?.readyState === EventSource.CLOSED) {
          // The browser only retries on its own after network errors, not HTTP errors.
          retryTimer = window.setTimeout(() => setAttempt((a) => a + 1), 5000);
        }
      };
    })();

    return () => {
      stopped = true;
      source?.close();
      window.clearTimeout(retryTimer);
    };
  }, [attempt]);

  return { state, connection, clockOffset, reconnect: () => setAttempt((a) => a + 1) };
}

/** Re-render every few seconds so relative times stay current. */
export function useNow(clockOffset: number, everyMs = 5000): number {
  const [now, setNow] = useState(() => Date.now() + clockOffset);
  useEffect(() => {
    setNow(Date.now() + clockOffset);
    const id = window.setInterval(() => setNow(Date.now() + clockOffset), everyMs);
    return () => window.clearInterval(id);
  }, [clockOffset, everyMs]);
  return now;
}
