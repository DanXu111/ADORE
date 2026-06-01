import { useTrace } from "./hooks/useTrace";
import Timeline from "./Timeline";
import { Loader2 } from "lucide-react";

interface Props {
  traceId: string | null;
}

export default function TraceDetail({ traceId }: Props) {
  const { trace, loading, error } = useTrace(traceId);

  if (!traceId) {
    return (
      <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
        Select a trace to view details.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground p-4">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading trace...
      </div>
    );
  }

  if (error || !trace) {
    return <div className="text-xs text-red-500 p-4">Failed to load trace.</div>;
  }

  const t = trace.trace;
  const durationMs = t.end_time_ns && t.start_time_ns
    ? Math.round((t.end_time_ns - t.start_time_ns) / 1_000_000)
    : 0;

  return (
    <div className="space-y-4">
      {/* Trace info */}
      <div className="space-y-1 text-xs">
        <div className="flex justify-between">
          <span className="text-muted-foreground">Trace ID</span>
          <span className="font-mono">{t.trace_id.slice(0, 12)}…</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Session</span>
          <span>{t.session_key}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Status</span>
          <span>{t.status_code === 1 ? "OK" : t.status_code === 2 ? "ERROR" : "UNSET"}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Duration</span>
          <span>{durationMs}ms</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Spans</span>
          <span>{t.span_count}</span>
        </div>
      </div>

      {/* Timeline */}
      <div>
        <h3 className="text-xs font-semibold mb-2 text-muted-foreground uppercase tracking-wide">Timeline</h3>
        <Timeline traceId={traceId} />
      </div>
    </div>
  );
}
