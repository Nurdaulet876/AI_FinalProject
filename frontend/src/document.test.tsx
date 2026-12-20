// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DocumentDetail } from "@/api/client";
import { DocumentPage } from "@/components/DocumentPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const document: DocumentDetail = {
  id: "doc",
  name: "Документ.txt",
  doc_type: "rent",
  created_at: "2026-12-20T12:00:00Z",
  expires_at: "2026-12-21T12:00:00Z",
  risk_score: 0,
  risk_count: 0,
  clauses: [{ clause_id: "1.1", text: "Текст." }],
  analysis: {
    parties: [],
    amounts: [],
    deadlines: [],
    obligations: [],
    risks: [],
    conflicts: [],
    risk_score: 0,
    grounded_ratio: null,
  },
};

describe("страница документа", () => {
  it("не показывает общий отчёт о качестве: он только на /quality", () => {
    const fetch = vi.fn(async () => Response.json([]));
    vi.stubGlobal("fetch", fetch);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <DocumentPage document={document} deleting={false} onDelete={() => {}} />
      </QueryClientProvider>,
    );

    expect(screen.getAllByRole("tab").map((tab) => tab.textContent?.replace(/\d+/g, "").trim())).toEqual([
      "Обзор",
      "Риски",
      "Чат",
    ]);
    expect(fetch).not.toHaveBeenCalledWith("/api/eval/latest", undefined);
  });
});
