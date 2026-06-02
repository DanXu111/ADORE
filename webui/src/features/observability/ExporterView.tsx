import { useExporter } from "./hooks/useExporter";
import { Loader2 } from "lucide-react";

export default function ExporterView() {
  const { status, loading, error } = useExporter();

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground p-4">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading exporter status...
      </div>
    );
  }

  if (error) {
    return <div className="text-xs text-red-500 p-4">Error: {error}</div>;
  }

  if (!status || status.status === "disabled") {
    return (
      <div className="flex items-center justify-center h-full text-xs text-muted-foreground p-4">
        Export is disabled. Configure exporter in observability settings.
      </div>
    );
  }

  const m = status.metrics;

  return (
    <div className="p-4 space-y-4 text-xs">
      <div className="flex items-center gap-2">
        <div className="h-2 w-2 rounded-full bg-green-500" />
        <span className="font-medium">{status.config?.type ?? "OTLP"} Exporter</span>
        {status.config?.endpoint && (
          <span className="text-muted-foreground font-mono">{status.config.endpoint}</span>
        )}
      </div>

      <div className="grid grid-cols-3 gap-3">
        <MetricCard label="Success" value={m?.success_count ?? 0} />
        <MetricCard label="Failures" value={m?.failure_count ?? 0} />
        <MetricCard label="Success Rate" value={`${m?.success_rate ?? 0}%`} />
        <MetricCard label="Avg Latency" value={`${m?.avg_latency_ms ?? 0} ms`} />
        <MetricCard label="Last Latency" value={`${m?.last_latency_ms ?? 0} ms`} />
        <MetricCard label="Last Error" value={m?.last_error || "None"} />
      </div>
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="border rounded-md p-2">
      <div className="text-muted-foreground">{label}</div>
      <div className="text-sm font-mono">{value}</div>
    </div>
  );
}
