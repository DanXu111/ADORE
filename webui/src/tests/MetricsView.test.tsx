import { render, screen, fireEvent } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import MetricsView from "@/features/observability/MetricsView";
import { ClientProvider } from "@/providers/ClientProvider";
import type { GlobalMetrics, ToolMetric, ModelMetric } from "@/lib/types";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

function makeGlobalMetrics(): GlobalMetrics {
  return {
    trace_count: 100,
    span_count: 500,
    tool_calls: 200,
    tool_success: 190,
    tool_failure: 10,
    tool_success_rate: 95.0,
    tool_failure_rate: 5.0,
    llm_calls: 80,
    prompt_tokens: 100000,
    completion_tokens: 50000,
    total_tokens: 150000,
    error_count: 10,
    avg_latency_ms: 125,
    p50_latency_ms: 80,
    p95_latency_ms: 320,
  };
}

function makeToolMetrics(): ToolMetric[] {
  return [
    {
      tool_name: "read_file",
      calls: 100,
      success: 98,
      failure: 2,
      success_rate: 98.0,
      avg_latency_ms: 25,
      p95_latency_ms: 80,
    },
  ];
}

function makeModelMetrics(): ModelMetric[] {
  return [
    {
      provider: "anthropic",
      model: "claude-sonnet",
      calls: 50,
      prompt_tokens: 50000,
      completion_tokens: 25000,
      total_tokens: 75000,
      avg_latency_ms: 1500,
    },
  ];
}

describe("MetricsView", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/api/metrics/trends/latency")) {
        return jsonResponse([
          { bucket_ts: 1000, avg_latency_ms: 50, count: 3 },
        ]);
      }
      if (url.includes("/api/metrics/trends/tokens")) {
        return jsonResponse([{ bucket_ts: 1000, total_tokens: 5000 }]);
      }
      if (url.includes("/api/metrics/trends/success-rate")) {
        return jsonResponse([
          { bucket_ts: 1000, total: 10, success: 9, failure: 1, success_rate: 90 },
        ]);
      }
      if (url.includes("/api/metrics/tools")) {
        return jsonResponse(makeToolMetrics());
      }
      if (url.includes("/api/metrics/models")) {
        return jsonResponse(makeModelMetrics());
      }
      if (url.includes("/api/metrics")) {
        return jsonResponse(makeGlobalMetrics());
      }
      return jsonResponse([]);
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders time range buttons", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MetricsView />
      </ClientProvider>,
    );

    expect(await screen.findByText("1h")).toBeInTheDocument();
    expect(screen.getByText("24h")).toBeInTheDocument();
    expect(screen.getByText("7d")).toBeInTheDocument();
    expect(screen.getByText("All")).toBeInTheDocument();
  });

  it("renders overview cards with metric values", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MetricsView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Total Traces")).toBeInTheDocument();
    expect(screen.getByText("95%")).toBeInTheDocument();
    expect(screen.getByText("125ms")).toBeInTheDocument();
  });

  it("renders tool metrics table", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MetricsView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Tool Metrics")).toBeInTheDocument();
    expect(screen.getByText("read_file")).toBeInTheDocument();
  });

  it("renders model metrics table", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MetricsView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Model Metrics")).toBeInTheDocument();
  });

  it("switches time range when button is clicked", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MetricsView />
      </ClientProvider>,
    );

    const btn24h = await screen.findByText("24h");
    fireEvent.click(btn24h);

    // After clicking 24h, the fetch should be called with time_range=24h
    // Wait for re-render to complete
    await screen.findByText("Total Traces");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("time_range=24h"),
      expect.anything(),
    );
  });
});
