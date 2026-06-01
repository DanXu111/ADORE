import { useState } from "react";
import { useMetrics, type TimeRange } from "./hooks/useMetrics";
import OverviewCards from "./OverviewCards";
import ToolMetricsTable from "./ToolMetricsTable";
import ModelMetricsTable from "./ModelMetricsTable";
import TrendChart from "./TrendChart";
import { Loader2 } from "lucide-react";

const TIME_RANGES: { label: string; value: TimeRange }[] = [
  { label: "1h", value: "1h" },
  { label: "24h", value: "24h" },
  { label: "7d", value: "7d" },
  { label: "All", value: "all" },
];

export default function MetricsView() {
  const [timeRange, setTimeRange] = useState<TimeRange>("all");
  const {
    global,
    tools,
    models,
    latencyTrend,
    tokenTrend,
    successRateTrend,
    loading,
    error,
  } = useMetrics(timeRange);

  return (
    <div className="flex flex-col gap-4 p-4 overflow-y-auto">
      {/* Time range selector */}
      <div className="flex items-center gap-1 shrink-0">
        {TIME_RANGES.map((r) => (
          <button
            key={r.value}
            onClick={() => setTimeRange(r.value)}
            className={`px-2 py-0.5 text-xs rounded transition-colors ${
              timeRange === r.value
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {r.label}
          </button>
        ))}
      </div>

      {loading && (
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Loader2 className="h-3 w-3 animate-spin" />
          Loading metrics...
        </div>
      )}

      {error && (
        <p className="text-xs text-red-500">Failed to load metrics: {error}</p>
      )}

      {!loading && !error && (
        <>
          <OverviewCards metrics={global} />

          <div className="grid grid-cols-3 gap-4">
            <TrendChart
              data={latencyTrend}
              valueKey="avg_latency_ms"
              title="Avg Latency Trend"
            />
            <TrendChart
              data={tokenTrend}
              valueKey="total_tokens"
              title="Token Usage Trend"
            />
            <TrendChart
              data={successRateTrend}
              valueKey="success_rate"
              title="Success Rate Trend"
            />
          </div>

          <div>
            <h2 className="text-sm font-semibold mb-2">Tool Metrics</h2>
            <ToolMetricsTable tools={tools} />
          </div>

          <div>
            <h2 className="text-sm font-semibold mb-2">Model Metrics</h2>
            <ModelMetricsTable models={models} />
          </div>
        </>
      )}
    </div>
  );
}
