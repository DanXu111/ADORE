import { useState } from "react";
import { useTraces } from "./hooks/useTraces";
import TraceList from "./TraceList";
import TraceDetail from "./TraceDetail";
import MetricsView from "./MetricsView";
import MemoryView from "./MemoryView";
import GraphView from "./GraphView";
import ExporterView from "./ExporterView";

interface Props {
  onBackToChat: () => void;
}

type Tab = "traces" | "graph" | "metrics" | "memory" | "exporters";

const TAB_OPTIONS: { key: Tab; label: string }[] = [
  { key: "traces", label: "Traces" },
  { key: "graph", label: "Graph" },
  { key: "metrics", label: "Metrics" },
  { key: "memory", label: "Memory" },
  { key: "exporters", label: "Exporters" },
];

export default function ObservabilityView({ onBackToChat }: Props) {
  const [tab, setTab] = useState<Tab>("traces");
  const { traces, total, loading, error } = useTraces();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <div className="flex flex-col h-full bg-background">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2 border-b shrink-0">
        <div className="flex items-center gap-4">
          <h1 className="text-sm font-semibold">Agent Observability</h1>
          <div className="flex items-center gap-1">
            {TAB_OPTIONS.map((t) => (
              <button
                key={t.key}
                onClick={() => setTab(t.key)}
                className={`px-2 py-0.5 text-xs rounded transition-colors ${
                  tab === t.key
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>
        <button
          onClick={onBackToChat}
          className="text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          Back to Chat
        </button>
      </div>

      {/* Body */}
      {tab === "traces" ? (
        <div className="flex flex-1 min-h-0">
          <div className="w-64 shrink-0 border-r overflow-hidden">
            <TraceList
              traces={traces}
              total={total}
              loading={loading}
              error={error}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
          </div>
          <div className="flex-1 overflow-y-auto p-4">
            <TraceDetail traceId={selectedId} />
          </div>
        </div>
      ) : tab === "graph" ? (
        <div className="flex flex-1 min-h-0">
          <div className="w-64 shrink-0 border-r overflow-hidden">
            <TraceList
              traces={traces}
              total={total}
              loading={loading}
              error={error}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
          </div>
          <div className="flex-1 min-h-0">
            <GraphView traceId={selectedId} />
          </div>
        </div>
      ) : tab === "metrics" ? (
        <div className="flex-1 min-h-0 overflow-y-auto">
          <MetricsView />
        </div>
      ) : tab === "memory" ? (
        <div className="flex-1 min-h-0 overflow-y-auto">
          <MemoryView />
        </div>
      ) : (
        <div className="flex-1 min-h-0 overflow-y-auto">
          <ExporterView />
        </div>
      )}
    </div>
  );
}
