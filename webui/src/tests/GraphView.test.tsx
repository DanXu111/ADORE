import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import GraphView from "@/features/observability/GraphView";
import { ClientProvider } from "@/providers/ClientProvider";
import type { GraphPayload } from "@/lib/types";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

function makeGraphPayload(): GraphPayload {
  return {
    trace_id: "test-trace",
    nodes: [
      {
        id: "root",
        type: "root",
        data: {
          label: "Turn",
          name: "agent.turn",
          duration_ms: 100,
          status: "ok",
          tool_name: null,
          model: null,
          prompt_tokens: null,
          completion_tokens: null,
          total_tokens: null,
          attributes: {},
        },
        position: { x: 0, y: 0 },
      },
      {
        id: "llm1",
        type: "llm",
        data: {
          label: "LLM: claude-sonnet",
          name: "llm.call",
          duration_ms: 50,
          status: "ok",
          tool_name: null,
          model: "claude-sonnet",
          prompt_tokens: 100,
          completion_tokens: 50,
          total_tokens: 150,
          attributes: {},
        },
        position: { x: 0, y: 100 },
      },
    ],
    edges: [
      { id: "root->llm1", source: "root", target: "llm1" },
    ],
  };
}

describe("GraphView", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/api/traces/") && url.includes("/graph")) {
        return jsonResponse(makeGraphPayload());
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders placeholder when no traceId", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <GraphView traceId={null} />
      </ClientProvider>,
    );

    expect(screen.getByText("Select a trace to view its graph.")).toBeInTheDocument();
  });

  it("shows loading state with spinner", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <GraphView traceId="test-trace" />
      </ClientProvider>,
    );

    expect(screen.getByText("Loading graph...")).toBeInTheDocument();
  });

  it("renders error state on fetch failure", async () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new Error("Network error");
    }));

    render(
      <ClientProvider client={{} as never} token="tok">
        <GraphView traceId="test-trace" />
      </ClientProvider>,
    );

    expect(await screen.findByText("Failed to load graph.")).toBeInTheDocument();
  });

  it("renders graph with nodes after loading", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <GraphView traceId="test-trace" />
      </ClientProvider>,
    );

    // React Flow renders a container with class .react-flow
    const container = await screen.findByTestId("rf__wrapper", {}, { timeout: 3000 });
    expect(container).toBeInTheDocument();
  });

  it("renders empty message when graph has no nodes", async () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/traces/") && url.includes("/graph")) {
        return jsonResponse({ trace_id: "t", nodes: [], edges: [] });
      }
      return jsonResponse({});
    }));

    render(
      <ClientProvider client={{} as never} token="tok">
        <GraphView traceId="test-trace" />
      </ClientProvider>,
    );

    expect(await screen.findByText("No spans found.")).toBeInTheDocument();
  });
});
