import type { TraceListItem } from "@/lib/types";
import { Loader2, CircleCheck, CircleX, Circle } from "lucide-react";

interface Props {
  traces: TraceListItem[];
  total: number;
  loading: boolean;
  error: string | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

function StatusIcon({ status }: { status: string }) {
  if (status === "ok") return <CircleCheck className="h-3 w-3 text-emerald-500" />;
  if (status === "error") return <CircleX className="h-3 w-3 text-red-500" />;
  return <Circle className="h-3 w-3 text-gray-400" />;
}

export default function TraceList({
  traces,
  total,
  loading,
  error,
  selectedId,
  onSelect,
}: Props) {
  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between px-3 py-2 border-b">
        <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          Traces ({total})
        </span>
        {loading && <Loader2 className="h-3 w-3 animate-spin text-muted-foreground" />}
      </div>

      {error && (
        <div className="px-3 py-2 text-xs text-red-500">{error}</div>
      )}

      <div className="flex-1 overflow-y-auto">
        {!loading && traces.length === 0 && !error && (
          <div className="px-3 py-8 text-xs text-muted-foreground text-center">
            No traces yet.
          </div>
        )}

        {traces.map((t) => {
          const isSelected = t.trace_id === selectedId;
          const date = new Date(t.start_time_ns / 1_000_000);
          const timeStr = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
          return (
            <button
              key={t.trace_id}
              onClick={() => onSelect(t.trace_id)}
              className={`w-full text-left px-3 py-2 border-b border-border/50 transition-colors hover:bg-accent/50 ${
                isSelected ? "bg-accent" : ""
              }`}
            >
              <div className="flex items-center gap-1.5 text-xs">
                <StatusIcon status={t.status} />
                <span className="font-mono truncate">{t.trace_id.slice(0, 12)}…</span>
              </div>
              <div className="flex items-center justify-between mt-0.5 text-[11px] text-muted-foreground">
                <span>{t.session_key.slice(0, 16)}</span>
                <span>{t.duration_ms}ms</span>
              </div>
              <div className="flex items-center justify-between text-[10px] text-muted-foreground/70">
                <span>{t.span_count} spans</span>
                <span>{timeStr}</span>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
