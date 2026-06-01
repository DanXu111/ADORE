import { useEffect, useState } from "react";
import { fetchTimeline } from "@/lib/api";
import type { TimelinePayload } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

export function useTimeline(traceId: string | null) {
  const { token } = useClient();
  const [timeline, setTimeline] = useState<TimelinePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!traceId) {
      setTimeline(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchTimeline(token, traceId)
      .then((data) => {
        if (!cancelled) setTimeline(data);
      })
      .catch((err) => {
        if (!cancelled) setError((err as Error).message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [token, traceId]);

  return { timeline, loading, error };
}
