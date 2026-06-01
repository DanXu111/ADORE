import type { ModelMetric } from "@/lib/types";

interface Props {
  models: ModelMetric[];
}

const TH = ({ children }: { children: React.ReactNode }) => (
  <th className="text-left text-[10px] font-medium text-muted-foreground px-2 py-1">
    {children}
  </th>
);

const TD = ({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) => (
  <td className={`px-2 py-0.5 text-xs tabular-nums ${className}`}>
    {children}
  </td>
);

export default function ModelMetricsTable({ models }: Props) {
  if (models.length === 0) {
    return (
      <p className="text-xs text-muted-foreground py-2">No model metrics yet.</p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr>
            <TH>Provider</TH>
            <TH>Model</TH>
            <TH>Calls</TH>
            <TH>Prompt Tokens</TH>
            <TH>Completion Tokens</TH>
            <TH>Avg Latency</TH>
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr
              key={`${m.provider}:${m.model}`}
              className="border-t border-border/50"
            >
              <TD className="font-mono">{m.provider}</TD>
              <TD className="font-mono truncate max-w-[120px]">{m.model}</TD>
              <TD>{m.calls.toLocaleString()}</TD>
              <TD>{m.prompt_tokens.toLocaleString()}</TD>
              <TD>{m.completion_tokens.toLocaleString()}</TD>
              <TD>{m.avg_latency_ms}ms</TD>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
