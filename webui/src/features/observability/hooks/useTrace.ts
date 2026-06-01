import { useEffect, useState } from "react";
import { fetchTrace } from "@/lib/api";
import type { TraceTree } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

export function useTrace(traceId: string | null) {
  const { token } = useClient();
  const [trace, setTrace] = useState<TraceTree | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!traceId) {
      setTrace(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchTrace(token, traceId)
      .then((data) => {
        if (!cancelled) setTrace(data);
      })
      .catch((err) => {
        if (!cancelled) setError((err as Error).message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [token, traceId]);

  return { trace, loading, error };
}
