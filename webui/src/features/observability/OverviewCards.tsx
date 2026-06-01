import type { GlobalMetrics } from "@/lib/types";

interface Props {
  metrics: GlobalMetrics | null;
}

const CARD_CLASS =
  "rounded-lg border bg-card p-3 flex flex-col items-center justify-center gap-1";

export default function OverviewCards({ metrics }: Props) {
  if (!metrics) return null;

  const cards = [
    { label: "Total Traces", value: metrics.trace_count.toLocaleString() },
    { label: "Tool Success", value: `${metrics.tool_success_rate}%` },
    { label: "Avg Latency", value: `${metrics.avg_latency_ms}ms` },
    { label: "P50 Latency", value: `${metrics.p50_latency_ms}ms` },
    { label: "P95 Latency", value: `${metrics.p95_latency_ms}ms` },
    { label: "Total Tokens", value: metrics.total_tokens.toLocaleString() },
    { label: "Tool Calls", value: metrics.tool_calls.toLocaleString() },
    { label: "LLM Calls", value: metrics.llm_calls.toLocaleString() },
  ];

  return (
    <div className="grid grid-cols-4 gap-2">
      {cards.map((c) => (
        <div key={c.label} className={CARD_CLASS}>
          <span className="text-[10px] text-muted-foreground">{c.label}</span>
          <span className="text-lg font-semibold tabular-nums">{c.value}</span>
        </div>
      ))}
    </div>
  );
}
