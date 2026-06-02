import { useEffect, useState } from "react";
import { fetchGraph } from "@/lib/api";
import type { GraphPayload } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

export function useGraph(traceId: string | null) {
  const { token } = useClient();
  const [graph, setGraph] = useState<GraphPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!traceId) {
      setGraph(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchGraph(token, traceId)
      .then((data) => {
        if (!cancelled) setGraph(data);
      })
      .catch((err) => {
        if (!cancelled) setError((err as Error).message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [token, traceId]);

  return { graph, loading, error };
}
