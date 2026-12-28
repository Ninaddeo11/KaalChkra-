// @vitest-environment jsdom
import { it, expect, afterEach } from "vitest";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClientProvider, QueryClient } from "@tanstack/react-query";
import { CasePanel, Techniques, Views } from "./Views";
import { Public } from "./Public";
import type { Data, Incident } from "./api";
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
function panel(role: string) {
  const i = {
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
    case: {
      key: "EV-1",
      state: "New",
      owner: "",
      verdict: null,
      notes: [{ at: "2026-01-07T02:30:00Z", by: "ana", text: "Called guard" }],
      history: [],
      opened: "2026-01-07",
      revision: 0,
    },
  } satisfies Incident;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CasePanel i={i} user={{ name: "ana", role, demo: true }} />
    </QueryClientProvider>,
  );
}
it("lets analysts work a case and needs a verdict to resolve", () => {
  panel("Analyst");
  expect(screen.getByText("Assign to me")).toBeTruthy();
  expect(screen.getByText("Mark Acknowledged")).toBeTruthy();
  const resolve = screen.getByText("Resolve") as HTMLButtonElement;
  expect(resolve.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Verdict"), {
    target: { value: "false_positive" },
  });
  expect(resolve.disabled).toBe(false);
  expect(screen.getByText("Called guard")).toBeTruthy();
});
it("shows viewers the case without controls", () => {
  panel("Viewer");
  expect(screen.getByText(/Unassigned/)).toBeTruthy();
  expect(screen.queryByText("Assign to me")).toBeNull();
  expect(screen.queryByLabelText("Case note")).toBeNull();
});
it("links ATT&CK tags to MITRE and physical tags to nothing", () => {
  const tag = (id: string, url: string) => ({
    id,
    name: id + " name",
    framework: url ? "MITRE ATT&CK" : "KAALCHAKRA physical",
    tactics: ["Exfiltration"],
    reason: "Because",
    url,
    events: ["EV-1"],
    first: "2026-01-07",
  });
  render(
    <MemoryRouter>
      <Techniques
        i={{
          id: "INC-0001",
          title: "Badge",
          events: ["EV-1"],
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
          attack: [
            tag("PHY-01", ""),
            tag("T1048.002", "https://attack.mitre.org/techniques/T1048/002/"),
          ],
        }}
      />
    </MemoryRouter>,
  );
  expect(screen.getByText("T1048.002").getAttribute("href")).toBe(
    "https://attack.mitre.org/techniques/T1048/002/",
  );
  expect(screen.getByText("PHY-01").getAttribute("href")).toBeNull();
});
