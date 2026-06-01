import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ObservabilityView from "@/features/observability/ObservabilityView";
import { ClientProvider } from "@/providers/ClientProvider";
import type { TraceListResponse } from "@/lib/types";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

function makeListResponse(): TraceListResponse {
  return {
    total: 2,
    items: [
      {
        trace_id: "t1",
        session_key: "u1",
        channel: "ws",
        start_time_ns: 1_000_000_000,
        span_count: 3,
        duration_ms: 400,
        status: "ok",
      },
      {
        trace_id: "t2",
        session_key: "u2",
        channel: "ws",
        start_time_ns: 1_000_050_000,
        span_count: 1,
        duration_ms: 200,
        status: "error",
      },
    ],
  };
}

describe("ObservabilityView", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders header with title and back button", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeListResponse())),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <ObservabilityView onBackToChat={() => {}} />
      </ClientProvider>,
    );

    expect(await screen.findByText("Agent Observability")).toBeInTheDocument();
    expect(screen.getByText("Back to Chat")).toBeInTheDocument();
  });

  it("renders trace list", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeListResponse())),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <ObservabilityView onBackToChat={() => {}} />
      </ClientProvider>,
    );

    expect(await screen.findByText("Traces (2)")).toBeInTheDocument();
    expect(screen.getByText(/t1/, { exact: false })).toBeInTheDocument();
    expect(screen.getByText(/t2/, { exact: false })).toBeInTheDocument();
  });

  it("shows back-to-chat fires callback", () => {
    const onBack = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeListResponse())),
    );

    render(
      <ClientProvider client={{} as never} token="tok">
        <ObservabilityView onBackToChat={onBack} />
      </ClientProvider>,
    );

    screen.getByText("Back to Chat").click();
    expect(onBack).toHaveBeenCalled();
  });
});
