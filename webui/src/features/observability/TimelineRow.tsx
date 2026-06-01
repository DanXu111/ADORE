import type { TimelineTrack } from "@/lib/types";
import TimelineBar from "./TimelineBar";

interface Props {
  track: TimelineTrack;
  totalDurationMs: number;
}

export default function TimelineRow({ track, totalDurationMs }: Props) {
  const padLeft = track.depth * 16;

  return (
    <div className="flex items-center gap-2 py-0.5 text-xs">
      <div
        className="w-48 shrink-0 truncate text-right text-muted-foreground"
        style={{ paddingLeft: padLeft }}
      >
        {track.name}
      </div>
      <div className="flex-1">
        <TimelineBar track={track} totalDurationMs={totalDurationMs} />
      </div>
      <div className="w-16 shrink-0 text-right tabular-nums text-muted-foreground">
        {track.duration_ms}ms
      </div>
    </div>
  );
}
