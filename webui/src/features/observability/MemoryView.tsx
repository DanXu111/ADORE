import { useState } from "react";
import { useMemory, type TimeRange } from "./hooks/useMemory";
import { Loader2 } from "lucide-react";

const TIME_RANGES: { label: string; value: TimeRange }[] = [
  { label: "1h", value: "1h" },
  { label: "24h", value: "24h" },
  { label: "7d", value: "7d" },
  { label: "All", value: "all" },
];

function formatMs(ms: number) {
  if (ms === 0) return "0ms";
  if (ms < 1) return `${Math.round(ms * 100) / 100}ms`;
  return `${Math.round(ms)}ms`;
}

export default function MemoryView() {
  const [timeRange, setTimeRange] = useState<TimeRange>("all");
  const { metrics, loading, error } = useMemory(timeRange);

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
          Loading memory metrics...
        </div>
      )}

      {error && (
        <p className="text-xs text-red-500">Failed to load memory metrics: {error}</p>
      )}

      {!loading && !error && metrics && (
        <>
          {/* Overview Cards */}
          <div className="grid grid-cols-4 gap-3">
            <div className="rounded-lg border p-3">
              <p className="text-[10px] text-muted-foreground">Retrievals</p>
              <p className="text-lg font-semibold">{metrics.retrieval_count}</p>
              <p className="text-[10px] text-muted-foreground">
                {metrics.retrieved_messages} msgs
              </p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-[10px] text-muted-foreground">Avg Retrieve Latency</p>
              <p className="text-lg font-semibold">
                {formatMs(metrics.avg_retrieval_latency_ms)}
              </p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-[10px] text-muted-foreground">Consolidations</p>
              <p className="text-lg font-semibold">{metrics.consolidation_count}</p>
              <p className="text-[10px] text-muted-foreground">
                {metrics.messages_archived} msgs archived
              </p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-[10px] text-muted-foreground">Dream Runs</p>
              <p className="text-lg font-semibold">{metrics.dream_runs}</p>
              <p className="text-[10px] text-muted-foreground">
                {metrics.dream_entries_processed} entries
              </p>
            </div>
          </div>

          <div>
            <h2 className="text-sm font-semibold mb-2">Memory Activity</h2>
            <p className="text-xs text-muted-foreground">
              Memory operations help keep the agent's context fresh. Retrievals
              load history for each turn, consolidations archive old messages,
              and Dream runs update long-term memory from conversation history.
            </p>
          </div>
        </>
      )}
    </div>
  );
}
