import { useEffect, useRef, useState } from "react";
import { fetchMemoryMetrics } from "@/lib/api";
import type { MemoryMetrics } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

const REFRESH_INTERVAL_MS = 10_000;

export type TimeRange = "1h" | "24h" | "7d" | "all";

export function useMemory(timeRange: TimeRange) {
  const { token } = useClient();
  const [metrics, setMetrics] = useState<MemoryMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = async () => {
    try {
      const result = await fetchMemoryMetrics(token, timeRange);
      setMetrics(result);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    load();
    timerRef.current = setInterval(load, REFRESH_INTERVAL_MS);
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, timeRange]);

  return { metrics, loading, error, refresh: load };
}
