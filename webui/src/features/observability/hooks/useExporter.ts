import { useEffect, useRef, useState } from "react";
import { fetchExporterStatus } from "@/lib/api";
import type { ExporterStatus } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

const REFRESH_INTERVAL_MS = 10_000;

export function useExporter() {
  const { token } = useClient();
  const [status, setStatus] = useState<ExporterStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = async () => {
    try {
      const result = await fetchExporterStatus(token);
      setStatus(result);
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
  }, [token]);

  return { status, loading, error, refresh: load };
}
