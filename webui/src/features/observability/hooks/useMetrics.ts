import { useEffect, useRef, useState } from "react";
import {
  fetchGlobalMetrics,
  fetchModelMetrics,
  fetchToolMetrics,
  fetchLatencyTrend,
  fetchTokenTrend,
  fetchSuccessRateTrend,
} from "@/lib/api";
import type {
  GlobalMetrics,
  ModelMetric,
  ToolMetric,
  TrendBucket,
} from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

const REFRESH_INTERVAL_MS = 10_000;

export type TimeRange = "1h" | "24h" | "7d" | "all";

export function useMetrics(timeRange: TimeRange) {
  const { token } = useClient();
  const [global, setGlobal] = useState<GlobalMetrics | null>(null);
  const [tools, setTools] = useState<ToolMetric[]>([]);
  const [models, setModels] = useState<ModelMetric[]>([]);
  const [latencyTrend, setLatencyTrend] = useState<TrendBucket[]>([]);
  const [tokenTrend, setTokenTrend] = useState<TrendBucket[]>([]);
  const [successRateTrend, setSuccessRateTrend] = useState<TrendBucket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = async () => {
    try {
      const results = await Promise.all([
        fetchGlobalMetrics(token, timeRange),
        fetchToolMetrics(token, timeRange),
        fetchModelMetrics(token, timeRange),
        fetchLatencyTrend(token, timeRange),
        fetchTokenTrend(token, timeRange),
        fetchSuccessRateTrend(token, timeRange),
      ]);
      setGlobal(results[0]);
      setTools(results[1]);
      setModels(results[2]);
      setLatencyTrend(results[3]);
      setTokenTrend(results[4]);
      setSuccessRateTrend(results[5]);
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

  return {
    global,
    tools,
    models,
    latencyTrend,
    tokenTrend,
    successRateTrend,
    loading,
    error,
    refresh: load,
  };
}
