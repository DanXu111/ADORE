import type { ToolMetric } from "@/lib/types";

interface Props {
  tools: ToolMetric[];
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

export default function ToolMetricsTable({ tools }: Props) {
  if (tools.length === 0) {
    return (
      <p className="text-xs text-muted-foreground py-2">No tool metrics yet.</p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr>
            <TH>Tool Name</TH>
            <TH>Calls</TH>
            <TH>Success Rate</TH>
            <TH>Avg Latency</TH>
            <TH>P95 Latency</TH>
          </tr>
        </thead>
        <tbody>
          {tools.map((t) => (
            <tr key={t.tool_name} className="border-t border-border/50">
              <TD className="font-mono">{t.tool_name}</TD>
              <TD>{t.calls.toLocaleString()}</TD>
              <TD className={t.success_rate < 90 ? "text-red-500" : ""}>
                {t.success_rate}%
              </TD>
              <TD>{t.avg_latency_ms}ms</TD>
              <TD>{t.p95_latency_ms}ms</TD>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
