import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import TraceList from "@/features/observability/TraceList";
import { ClientProvider } from "@/providers/ClientProvider";
import type { TraceListItem } from "@/lib/types";

function makeTrace(overrides: Partial<TraceListItem> = {}): TraceListItem {
  return {
    trace_id: "t1",
    session_key: "sesh",
    channel: "websocket",
    start_time_ns: 1_000_000_000,
    span_count: 3,
    duration_ms: 400,
    status: "ok",
    ...overrides,
  };
}

describe("TraceList", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders trace items", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <TraceList
          traces={[makeTrace(), makeTrace({ trace_id: "t2", status: "error" })]}
          total={2}
          loading={false}
          error={null}
          selectedId={null}
          onSelect={() => {}}
        />
      </ClientProvider>,
    );

    expect(await screen.findByText(/t1/, { exact: false })).toBeInTheDocument();
    expect(screen.getByText(/t2/, { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Traces (2)")).toBeInTheDocument();
  });

  it("fires onSelect when clicking a trace", async () => {
    const onSelect = vi.fn();
    render(
      <ClientProvider client={{} as never} token="tok">
        <TraceList
          traces={[makeTrace()]}
          total={1}
          loading={false}
          error={null}
          selectedId={null}
          onSelect={onSelect}
        />
      </ClientProvider>,
    );

    fireEvent.click(await screen.findByText(/t1/, { exact: false }));
    expect(onSelect).toHaveBeenCalledWith("t1");
  });

  it("shows loading spinner", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <TraceList
          traces={[]}
          total={0}
          loading={true}
          error={null}
          selectedId={null}
          onSelect={() => {}}
        />
      </ClientProvider>,
    );

    expect(screen.getByText("Traces (0)")).toBeInTheDocument();
    // loading spinner rendered
    const header = screen.getByText("Traces (0)").parentElement!;
    expect(header.querySelector(".animate-spin")).toBeTruthy();
  });

  it("shows error state", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <TraceList
          traces={[]}
          total={0}
          loading={false}
          error="Fetch failed"
          selectedId={null}
          onSelect={() => {}}
        />
      </ClientProvider>,
    );

    expect(screen.getByText("Fetch failed")).toBeInTheDocument();
  });

  it("shows empty state with no traces", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <TraceList
          traces={[]}
          total={0}
          loading={false}
          error={null}
          selectedId={null}
          onSelect={() => {}}
        />
      </ClientProvider>,
    );

    expect(screen.getByText("No traces yet.")).toBeInTheDocument();
  });
});
