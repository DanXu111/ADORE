import type { TrendBucket } from "@/lib/types";

interface Props {
  data: TrendBucket[];
  valueKey: string;
  title: string;
}

export default function TrendChart({ data, valueKey, title }: Props) {
  const values = data.map((d) => {
    const v = (d as unknown as Record<string, number>)[valueKey];
    return v ?? 0;
  });
  const max = Math.max(...values, 1);

  return (
    <div className="rounded-lg border p-3">
      <h3 className="text-[10px] text-muted-foreground mb-2">{title}</h3>
      {data.length === 0 ? (
        <p className="text-xs text-muted-foreground">No data</p>
      ) : (
        <div className="flex items-end gap-px h-16">
          {values.map((v, i) => (
            <div
              key={i}
              className="flex-1 bg-blue-500/60 hover:bg-blue-500 transition-colors rounded-t-sm"
              style={{ height: `${Math.max((v / max) * 100, 2)}%` }}
              title={`${v}`}
            />
          ))}
        </div>
      )}
    </div>
  );
}
