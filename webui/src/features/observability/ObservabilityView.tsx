import { useState } from "react";
import { useTraces } from "./hooks/useTraces";
import TraceList from "./TraceList";
import TraceDetail from "./TraceDetail";

interface Props {
  onBackToChat: () => void;
}

export default function ObservabilityView({ onBackToChat }: Props) {
  const { traces, total, loading, error } = useTraces();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <div className="flex flex-col h-full bg-background">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2 border-b shrink-0">
        <h1 className="text-sm font-semibold">Agent Observability</h1>
        <button
          onClick={onBackToChat}
          className="text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          Back to Chat
        </button>
      </div>

      {/* Body: two-column layout */}
      <div className="flex flex-1 min-h-0">
        {/* Left: Trace List */}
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

        {/* Right: Trace Detail + Timeline */}
        <div className="flex-1 overflow-y-auto p-4">
          <TraceDetail traceId={selectedId} />
        </div>
      </div>
    </div>
  );
}
