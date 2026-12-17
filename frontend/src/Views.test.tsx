// @vitest-environment jsdom
import { it, expect, afterEach } from "vitest";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { Views } from "./Views";
import { Public } from "./Public";
import type { Data } from "./api";
afterEach(cleanup);
it("links the landing page to login", () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Public />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(screen.getByText("Enter command centre").getAttribute("href")).toBe(
    "/login",
  );
});
function view(page: string) {
  const data = {
    incidents: [
      {
        id: "INC-0001",
        title: "Badge",
        events: [],
        severity: 88,
        tightness: 65,
        novelty: 87,
        status: "Active",
        version: "1",
        band: "Critical",
        risk: 81,
        confidence: 77,
        created: "2026-01-07",
        updated: "2026-01-07",
      },
    ],
    predictions: [
      {
        id: "E1",
        rule_id: "P-01",
        rule_version: "1",
        source: "badge",
        type: "PREDICTED",
        target: "D-9",
        confidence: 75,
        incident: "INC-0001",
        dimension_scores: {},
        reason: "Unusual door",
        timestamp: "2026-01-07",
        evidence_ids: [],
      },
    ],
    nodes: [],
    events: [],
    edges: [],
    rejected: [],
    metrics: {},
    status: "Idle",
    seq: 0,
    run: "demo",
  } satisfies Data;
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <Views
          page={page}
          user={{ name: "viewer", role: "Viewer", demo: true }}
          data={data}
          incident="INC-0001"
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}
it("filters incidents and links to the investigation", () => {
  view("incidents");
  expect(screen.getByRole("link").getAttribute("href")).toBe(
    "/app/incidents/INC-0001",
  );
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "xyz" } });
  expect(screen.queryByRole("link")).toBeNull();
});
it("denies viewer simulation", () => {
  view("simulator");
  expect(screen.getByText("Access denied")).toBeTruthy();
});
it("reveals prediction rationale", () => {
  view("predictions");
  fireEvent.click(screen.getByText("P-01"));
  expect(screen.getByText("Unusual door").closest("details")?.open).toBe(true);
});
