import { useTimeline } from "./hooks/useTimeline";
import TimelineRow from "./TimelineRow";
import { Loader2 } from "lucide-react";

interface Props {
  traceId: string | null;
}

export default function Timeline({ traceId }: Props) {
  const { timeline, loading, error } = useTimeline(traceId);

  if (!traceId) {
    return (
      <div className="text-xs text-muted-foreground p-4">
        Select a trace to view its timeline.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground p-4">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading timeline...
      </div>
    );
  }

  if (error) {
    return <div className="text-xs text-red-500 p-4">Failed to load timeline.</div>;
  }

  if (!timeline || timeline.tracks.length === 0) {
    return <div className="text-xs text-muted-foreground p-4">No spans found.</div>;
  }

  const summary = timeline.summary;

  return (
    <div className="space-y-3">
      {/* Summary stats */}
      <div className="grid grid-cols-4 gap-2 text-[11px]">
        <Stat label="LLM" value={`${summary.llm_time_ms}ms`} />
        <Stat label="Tool" value={`${summary.tool_time_ms}ms`} />
        <Stat label="Memory" value={`${summary.memory_time_ms}ms`} />
        <Stat label="Tokens" value={String(summary.total_tokens)} />
        <Stat label="LLM Calls" value={String(summary.llm_calls)} />
        <Stat label="Tool Calls" value={String(summary.tool_calls)} />
        <Stat label="Errors" value={String(summary.error_count)} />
        <Stat label="Overhead" value={`${summary.overhead_ms}ms`} />
      </div>

      {/* Waterfall */}
      <div className="space-y-0.5">
        {timeline.tracks.map((t) => (
          <TimelineRow
            key={t.span_id}
            track={t}
            totalDurationMs={timeline.total_duration_ms}
          />
        ))}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-1">
      <span className="text-muted-foreground">{label}</span>
      <span className="tabular-nums font-medium">{value}</span>
    </div>
  );
}
