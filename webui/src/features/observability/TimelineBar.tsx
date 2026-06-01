import type { TimelineTrack } from "@/lib/types";

interface Props {
  track: TimelineTrack;
  totalDurationMs: number;
}

const COLOR_CLASS: Record<string, string> = {
  "llm.call": "bg-blue-500",
  "agent.turn": "bg-gray-400",
  "agent.iteration": "bg-gray-300",
  error: "bg-red-500",
};

function barColor(track: TimelineTrack): string {
  if (track.status === "ERROR") return COLOR_CLASS.error;
  if (COLOR_CLASS[track.name]) return COLOR_CLASS[track.name];
  if (track.name.startsWith("tool.")) return "bg-emerald-500";
  if (track.name.startsWith("memory.")) return "bg-purple-500";
  if (track.name.startsWith("agent.")) return "bg-gray-300";
  return "bg-gray-400";
}

export default function TimelineBar({ track, totalDurationMs }: Props) {
  if (totalDurationMs <= 0) return null;
  const leftPct = (track.start_offset_ms / totalDurationMs) * 100;
  const widthPct = Math.max((track.duration_ms / totalDurationMs) * 100, 0.5);

  return (
    <div className="group relative flex items-center w-full h-6">
      <div
        className={`absolute h-4 rounded ${barColor(track)} opacity-80 group-hover:opacity-100 transition-opacity`}
        style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
        title={`${track.name} — ${track.duration_ms}ms`}
      />
    </div>
  );
}
