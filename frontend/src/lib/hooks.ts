import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { RunEvent } from "./types";

/** GET with optional polling. `path === null` disables the request. */
export function useApi<T>(path: string | null, pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(!!path);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!path) { setData(null); setLoading(false); return; }
    let alive = true;
    const load = () =>
      api.get<T>(path)
        .then((d) => { if (alive) { setData(d); setError(null); } })
        .catch((e: Error) => { if (alive) setError(e.message); })
        .finally(() => { if (alive) setLoading(false); });
    setLoading(true);
    load();
    const t = pollMs ? setInterval(load, pollMs) : undefined;
    return () => { alive = false; if (t) clearInterval(t); };
  }, [path, pollMs, tick]);

  return { data, error, loading, reload };
}

/** Server-sent run events. Resumes from the last seen id after a refresh or reconnect, so nothing is lost. */
export function useRunStream(runId: string | null) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [finished, setFinished] = useState<string | null>(null);
  const [connected, setConnected] = useState(false);
  const last = useRef(0);

  useEffect(() => {
    setEvents([]); setFinished(null); last.current = 0;
    if (!runId) return;
    let es: EventSource | null = null;
    let closed = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const open = () => {
      es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/stream?after=${last.current}`);
      es.onopen = () => setConnected(true);
      es.addEventListener("run_event", (m) => {
        const e = JSON.parse((m as MessageEvent).data) as RunEvent;
        if (e.id <= last.current) return;
        last.current = e.id;
        setEvents((prev) => (prev.length > 3000 ? [...prev.slice(-2000), e] : [...prev, e]));
      });
      es.addEventListener("run_finished", (m) => {
        setFinished(JSON.parse((m as MessageEvent).data).status);
        closed = true; es?.close(); setConnected(false);
      });
      es.onerror = () => {
        setConnected(false); es?.close();
        if (!closed) retry = setTimeout(open, 2000);
      };
    };
    open();
    return () => { closed = true; es?.close(); if (retry) clearTimeout(retry); };
  }, [runId]);

  return { events, finished, connected };
}

export function useLocalState<T>(key: string, initial: T) {
  const [v, setV] = useState<T>(() => {
    try { const s = localStorage.getItem(key); return s ? (JSON.parse(s) as T) : initial; } catch { return initial; }
  });
  useEffect(() => { localStorage.setItem(key, JSON.stringify(v)); }, [key, v]);
  return [v, setV] as const;
}
