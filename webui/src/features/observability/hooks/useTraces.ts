import { useEffect, useRef, useState } from "react";
import { fetchTraces } from "@/lib/api";
import type { TraceListItem } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

const REFRESH_INTERVAL_MS = 5000;

export function useTraces() {
  const { token } = useClient();
  const [traces, setTraces] = useState<TraceListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = async () => {
    try {
      const result = await fetchTraces(token);
      setTraces(result.items);
      setTotal(result.total);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    timerRef.current = setInterval(load, REFRESH_INTERVAL_MS);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  return { traces, total, loading, error, refresh: load };
}
