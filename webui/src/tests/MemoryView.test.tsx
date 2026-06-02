import { render, screen, fireEvent } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import MemoryView from "@/features/observability/MemoryView";
import { ClientProvider } from "@/providers/ClientProvider";
import type { MemoryMetrics } from "@/lib/types";

function jsonResponse(body: unknown): Response {
  return {
    ok: true,
    status: 200,
    json: async () => body,
  } as Response;
}

function makeMemoryMetrics(): MemoryMetrics {
  return {
    retrieval_count: 15,
    retrieved_messages: 200,
    avg_retrieval_latency_ms: 12.5,
    consolidation_count: 3,
    messages_archived: 150,
    dream_runs: 5,
    dream_entries_processed: 400,
  };
}

describe("MemoryView", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/api/metrics/memory")) {
        return jsonResponse(makeMemoryMetrics());
      }
      return jsonResponse({});
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders time range buttons", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MemoryView />
      </ClientProvider>,
    );

    expect(await screen.findByText("1h")).toBeInTheDocument();
    expect(screen.getByText("24h")).toBeInTheDocument();
    expect(screen.getByText("7d")).toBeInTheDocument();
    expect(screen.getByText("All")).toBeInTheDocument();
  });

  it("renders overview cards with memory metric values", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MemoryView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Retrievals")).toBeInTheDocument();
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText("200 msgs")).toBeInTheDocument();
    expect(screen.getByText("Consolidations")).toBeInTheDocument();
    expect(screen.getByText("150 msgs archived")).toBeInTheDocument();
    expect(screen.getByText("Dream Runs")).toBeInTheDocument();
    expect(screen.getByText("5")).toBeInTheDocument();
  });

  it("renders memory activity section", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MemoryView />
      </ClientProvider>,
    );

    expect(await screen.findByText("Memory Activity")).toBeInTheDocument();
  });

  it("shows loading state initially", () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MemoryView />
      </ClientProvider>,
    );

    expect(screen.getByText("Loading memory metrics...")).toBeInTheDocument();
  });

  it("switches time range when button is clicked", async () => {
    render(
      <ClientProvider client={{} as never} token="tok">
        <MemoryView />
      </ClientProvider>,
    );

    const btn24h = await screen.findByText("24h");
    fireEvent.click(btn24h);

    await screen.findByText("Retrievals");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("time_range=24h"),
      expect.anything(),
    );
  });
});
