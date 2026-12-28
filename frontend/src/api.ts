import { create } from "zustand";
import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
export type Profile = {
  name: string;
  role: string;
  demo: boolean;
  showcase?: boolean;
};
export type Sources = {
  sources: {
    name: string;
    target: string;
    mapping: string;
    interval_seconds: number;
    retain_hours: number;
    state: string;
    polls: number;
    last: string | null;
    accepted: number;
    total_accepted: number;
    rejected: number;
    error: string;
  }[];
  sensor: {
    enabled: boolean;
    upcoming: { slot: string; scenario: string; done: boolean }[];
  };
};
export type Entity = {
  id: string;
  label: string;
  type: string;
  events: string[];
  risk: number;
  created: string;
  updated: string;
  incidents: string[];
  predicted: boolean;
};
export type Edge = {
  id: string;
  source: string;
  target: string;
  type: string;
  confidence: number;
  dimension_scores: Record<string, number>;
  rule_id: string;
  rule_version: string;
  reason: string;
  timestamp: string;
  incident: string;
  evidence_ids: string[];
};
export type Scenario = {
  name: string;
  title: string;
  kind: "attack" | "control";
  summary: string;
  events: number;
  expected: {
    incident?: boolean;
    band?: string;
    rules?: string[];
    decoys_rejected?: boolean;
    attack?: string[];
  };
};
export type Incident = {
  id: string;
  title: string;
  events: string[];
  risk: number;
  band: string;
  confidence: number;
  severity: number;
  tightness: number;
  novelty: number;
  created: string;
  updated: string;
  status: string;
  version: string;
  case?: Case;
  attack?: AttackTag[];
};
export type AttackTag = {
  id: string;
  name: string;
  framework: string;
  tactics: string[];
  reason: string;
  url: string;
  events: string[];
  first: string;
};
export const STATES = [
  "New",
  "Acknowledged",
  "Investigating",
  "Resolved",
] as const;
export const VERDICTS = {
  true_positive: "True positive",
  false_positive: "False positive",
  benign: "Benign (authorised activity)",
} as const;
export type Case = {
  key: string;
  state: (typeof STATES)[number];
  owner: string;
  verdict: keyof typeof VERDICTS | null;
  notes: { at: string; by: string; text: string }[];
  history: {
    at: string;
    by: string;
    field: string;
    old: string | null;
    new: string | null;
  }[];
  opened: string;
  revision: number;
};
export type Webhooks = {
  enabled: boolean;
  target: string;
  band: string;
  signed: boolean;
  pending: number;
  recent: {
    id: string;
    type: string;
    incident: string;
    at: string;
    result: string;
    attempts: number;
    ok: boolean;
  }[];
};
export type RecordEvent = {
  event_id: string;
  timestamp: string;
  action: string;
  source: string;
  entity_id: string;
  target_id: string;
  hash: string;
  attributes: { background?: boolean; decoy?: string };
};
export type Data = {
  nodes: Entity[];
  edges: Edge[];
  incidents: Incident[];
  predictions: Edge[];
  events: RecordEvent[];
  rejected: unknown[];
  metrics: Record<string, string | number>;
  status: string;
  seq: number;
  run: string;
  clock?: string | null;
  live?: Live | null;
};
export type Live = {
  warp: number;
  warps: number[];
  seed: number;
  clock: string;
  retain_hours: number;
  close_after_minutes: number;
  upcoming: number;
  injected: {
    name: string;
    title: string;
    kind: string;
    seed: number;
    at: string;
    events: number;
  }[];
};
export const useUI = create<{
  online: boolean;
  selected: string;
  compact: boolean;
}>(() => ({ online: false, selected: "", compact: false }));
export async function api<T>(
  path: string,
  body?: unknown,
  retry = true,
): Promise<T> {
  const res = await fetch(
    "/v1/" + path,
    body !== undefined
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (res.status === 401 && retry && path !== "login") {
    if ((await fetch("/v1/refresh", { method: "POST" })).ok)
      return api(path, body, false);
    if (location.pathname.startsWith("/app")) location.replace("/login");
  }
  if (!res.ok) throw Error((await res.json()).title || res.statusText);
  return res.json();
}
export function useStream(start: number | undefined) {
  const qc = useQueryClient();
  const ready = start !== undefined;
  useEffect(() => {
    if (!ready) return;
    let seq = start!,
      dead = false,
      ws: WebSocket,
      timer: number;
    function connect() {
      ws = new WebSocket(
        location.origin.replace(/^http/, "ws") + "/v1/stream?since_seq=" + seq,
      );
      ws.onopen = () => {
        useUI.setState({ online: true });
        qc.invalidateQueries({ queryKey: ["workspace"] });
      };
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data);
        seq = msg.seq;
        if (msg.type !== "heartbeat") {
          clearTimeout(timer);
          timer = window.setTimeout(
            () => qc.invalidateQueries({ queryKey: ["workspace"] }),
            70,
          );
        }
      };
      ws.onclose = () => {
        useUI.setState({ online: false });
        if (!dead)
          timer = window.setTimeout(async () => {
            await api("me").catch(() => null);
            if (!dead) connect();
          }, 1800);
      };
    }
    connect();
    return () => {
      dead = true;
      clearTimeout(timer);
      ws.close();
    };
  }, [ready, qc]);
}
export const stamp = (s: string) =>
  s.slice(0, 10) + "  " + s.slice(11, 19) + " UTC";
export const short = (s: string) => s.slice(11, 19);
export const fmt = (v: number) => v.toFixed(1);
export function save(name: string, value: string, type = "application/json") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([value], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
