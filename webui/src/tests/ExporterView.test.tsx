import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ExporterView from "@/features/observability/ExporterView";
import { ClientProvider } from "@/providers/ClientProvider";
import type { ExporterStatus } from "@/lib/types";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

function makeEnabledStatus(): ExporterStatus {
  return {
    status: "enabled",
    config: {
      type: "otlp",
      endpoint: "http://localhost:4318/v1/traces",
    },
    metrics: {
      success_count: 10,
      failure_count: 2,
      success_rate: 83.3,
      last_latency_ms: 12.5,
      last_success_ts: 1234567890,
      last_error: "",
      last_error_ts: 0,
      avg_latency_ms: 10.2,
    },
  };
}

function makeDisabledStatus(): ExporterStatus {
  return { status: "disabled" };
}

describe("ExporterView", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/api/exporters")) {
        return jsonResponse(makeEnabledStatus());
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows loading state initially", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <ExporterView />
      </ClientProvider>,
    );

    expect(screen.getByText("Loading exporter status...")).toBeInTheDocument();
  });

  it("renders disabled message when exporter is disabled", async () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/api/exporters")) {
        return jsonResponse(makeDisabledStatus());
      }
      return jsonResponse({});
    }));

    render(
      <ClientProvider client={{} as never} token="tok">
        <ExporterView />
      </ClientProvider>,
    );

    expect(await screen.findByText(/Export is disabled/)).toBeInTheDocument();
  });

  it("renders error state on fetch failure", async () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("fetch", vi.fn(async () => {
      throw new Error("Network error");
    }));

    render(
      <ClientProvider client={{} as never} token="tok">
        <ExporterView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Error: Network error")).toBeInTheDocument();
  });

  it("renders exporter type and endpoint when enabled", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <ExporterView />
      </ClientProvider>,
    );

    expect(await screen.findByText("otlp Exporter")).toBeInTheDocument();
    expect(screen.getByText("http://localhost:4318/v1/traces")).toBeInTheDocument();
  });

  it("renders metric cards with correct values", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <ExporterView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Success")).toBeInTheDocument();
    expect(screen.getByText("10")).toBeInTheDocument();
    expect(screen.getByText("Failures")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("83.3%")).toBeInTheDocument();
    expect(screen.getByText("10.2 ms")).toBeInTheDocument();
    expect(screen.getByText("12.5 ms")).toBeInTheDocument();
    expect(screen.getByText("None")).toBeInTheDocument();
  });
});
