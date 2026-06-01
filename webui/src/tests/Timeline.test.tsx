import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import Timeline from "@/features/observability/Timeline";
import { ClientProvider } from "@/providers/ClientProvider";
import type { TimelinePayload } from "@/lib/types";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

function makeTimeline(): TimelinePayload {
  return {
    trace_id: "t1",
    total_duration_ms: 100,
    summary: {
      llm_time_ms: 80,
      tool_time_ms: 12,
      memory_time_ms: 0,
      overhead_ms: 8,
      llm_calls: 2,
      tool_calls: 1,
      memory_calls: 0,
      error_count: 0,
      total_tokens: 200,
    },
    tracks: [
      {
        span_id: "s1",
        parent_span_id: null,
        depth: 0,
        name: "agent.turn",
        start_offset_ms: 0,
        duration_ms: 100,
        status: "OK",
      },
      {
        span_id: "s2",
        parent_span_id: "s1",
        depth: 1,
        name: "llm.call",
        start_offset_ms: 5,
        duration_ms: 40,
        status: "OK",
      },
      {
        span_id: "s3",
        parent_span_id: "s1",
        depth: 1,
        name: "tool.exec",
        start_offset_ms: 50,
        duration_ms: 10,
        status: "OK",
      },
    ],
  };
}

describe("Timeline", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows placeholder when no trace is selected", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <Timeline traceId={null} />
      </ClientProvider>,
    );

    expect(
      await screen.findByText("Select a trace to view its timeline."),
    ).toBeInTheDocument();
  });

  it("renders timeline with correct number of rows", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeTimeline())),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <Timeline traceId="t1" />
      </ClientProvider>,
    );

    expect(await screen.findByText("agent.turn")).toBeInTheDocument();
    expect(screen.getByText("llm.call")).toBeInTheDocument();
    expect(screen.getByText("tool.exec")).toBeInTheDocument();
  });

  it("shows summary stats when timeline loads", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeTimeline())),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <Timeline traceId="t1" />
      </ClientProvider>,
    );

    expect(await screen.findByText("80ms")).toBeInTheDocument();
    expect(screen.getByText("12ms")).toBeInTheDocument();
    expect(screen.getByText("8ms")).toBeInTheDocument();
    expect(screen.getByText("200")).toBeInTheDocument();
  });

  it("shows loading state", async () => {
    // never resolves — stays in loading
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <Timeline traceId="t1" />
      </ClientProvider>,
    );

    expect(await screen.findByText("Loading timeline...")).toBeInTheDocument();
  });

  it("shows error state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({ ok: false, status: 500, json: async () => ({}) } as Response)),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <Timeline traceId="t1" />
      </ClientProvider>,
    );

    expect(await screen.findByText("Failed to load timeline.")).toBeInTheDocument();
  });

  it("shows empty state for timeline with no tracks", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ ...makeTimeline(), tracks: [] }),
      ),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <Timeline traceId="t1" />
      </ClientProvider>,
    );

    expect(await screen.findByText("No spans found.")).toBeInTheDocument();
  });
});
