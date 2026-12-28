import { lazy, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AreaChart,
  Area,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  api,
  fmt,
  stamp,
  short,
  save,
  STATES,
  VERDICTS,
  type Data,
  type Incident,
  type Profile,
  type RecordEvent,
  type Scenario,
  type Sources,
  type Webhooks,
} from "./api";
import { EdgeInfo, Raw } from "./Evidence";
import ShlokaExperience from "./ShlokaExperience";

const Graph = lazy(() => import("./Graph"));
type Props = { data: Data; user: Profile; incident: string; page: string };
function Cases({ data }: { data: Data }) {
  const [q, set] = useState("");
  return (
    <article className="panel">
      <h3>Latest incidents</h3>
      <input
        placeholder="Filter by ID, severity or status"
        onChange={(e) => set(e.target.value)}
      />
      {data.incidents
        .filter((i) =>
          JSON.stringify(i).toLowerCase().includes(q.toLowerCase()),
        )
        .map((i) => (
          <Link className="line" key={i.id} to={"/app/incidents/" + i.id}>
            <b className={i.band}>{i.band}</b>
            <strong>{i.title}</strong>
            <code>{i.id}</code>
            <span>
              Risk {fmt(i.risk)} · {fmt(i.confidence)}% confidence · {i.status}
              {i.case &&
                " · Case " +
                  i.case.state +
                  (i.case.owner ? " (" + i.case.owner + ")" : "")}
            </span>
            <small>
              Created {stamp(i.created)} · Updated {stamp(i.updated)}
              {i.attack?.length
                ? " · " + i.attack.map((t) => t.id).join(", ")
                : ""}
            </small>
            Investigate →
          </Link>
        ))}
    </article>
  );
}
function Hops({ data, incident }: Pick<Props, "data" | "incident">) {
  return (
    <article className="panel">
      <h3>Predicted next hops</h3>
      <p>Rule-based estimates. Dashed links do not contribute to risk.</p>
      {data.predictions
        .filter((v) => !incident || v.incident === incident)
        .map((v) => (
          <details key={v.id}>
            <summary>
              <code>{v.rule_id}</code> · {v.target} · {fmt(v.confidence)}% ·{" "}
              {data.nodes.find((n) => n.id === v.target)?.predicted
                ? "Predicted target"
                : "Previously observed"}
            </summary>
            <EdgeInfo edge={v} />
          </details>
        ))}
    </article>
  );
}
function Overview({ data: d }: Props) {
  const buckets: Record<string, number> = {};
  d.edges
    .filter(
      (v) =>
        ["USED", "OPENED", "CONNECTED_TO", "COMMUNICATED_WITH"].includes(
          v.type,
        ) && v.rule_id === "OBS",
    )
    .forEach((e) => {
      const key = e.timestamp.slice(5, 13);
      buckets[key] = (buckets[key] || 0) + 1;
    });
  const chart = Object.entries(buckets)
    .sort()
    .map(([k, count]) => ({ hour: k.slice(-2) + ":00", count }));
  return (
    <>
      <p>Observe. Correlate. Investigate. Anticipate.</p>
      <div className="metrics">
        {Object.entries(d.metrics).map(([k, v]) => (
          <div className="panel" key={k}>
            <small>{k}</small>
            <strong>
              {v}
              {k.includes("confidence") ? "%" : ""}
            </strong>
          </div>
        ))}
      </div>
      <Cases data={d} />
      <div className="grid2">
        <section className="panel">
          <h3>Threat activity · observed links / UTC hour</h3>
          <ResponsiveContainer width="100%" height={208}>
            <AreaChart data={chart}>
              <XAxis dataKey="hour" fontSize={11} />
              <YAxis width={35} />
              <Tooltip contentStyle={{ background: "#0b1c34" }} />
              <Area
                type="monotone"
                dataKey="count"
                stroke="#55bbff"
                fill="#55bbff35"
              />
            </AreaChart>
          </ResponsiveContainer>
        </section>
        <div className="panel">
          <h3>Incident severity</h3>
          {["Critical", "High", "Medium", "Low"].map((k) => (
            <div className="line" key={k}>
              <b className={k}>{k}</b>
              <span>{d.incidents.filter((i) => i.band === k).length}</span>
            </div>
          ))}
        </div>
        <div className="panel">
          <h3>High-risk entities</h3>
          {d.nodes
            .filter((n) => n.risk >= 55)
            .slice(0, 6)
            .map((n) => (
              <Link
                key={n.id}
                to={"/app/events?q=" + encodeURIComponent(n.id)}
                className="line"
              >
                {n.label}
                <code>{fmt(n.risk)}</code>
              </Link>
            ))}
        </div>
        <Hops data={d} incident="" />
      </div>
      <Feed data={d} />
    </>
  );
}
function Feed({ data }: { data: Data }) {
  return (
    <section className="panel">
      <h3>Recent security events</h3>
      {[...data.events]
        .sort(
          (a, b) =>
            Number(!!a.attributes.background) -
              Number(!!b.attributes.background) ||
            b.timestamp.localeCompare(a.timestamp),
        )
        .slice(0, 8)
        .map((e) => (
          <Link
            key={e.event_id}
            to={"/app/events?q=" + e.event_id}
            className="line"
          >
            <code>{short(e.timestamp)}</code>
            {e.source} · {e.action} → {e.target_id}
            <span>{e.attributes.decoy}</span>
          </Link>
        ))}
    </section>
  );
}
function Exports({ i, user }: { i: Incident; user: Profile }) {
  return (
    <article className="panel">
      <h3>
        {i.id} · {i.title} · {i.band} {fmt(i.risk)}
      </h3>
      {user.role !== "Viewer" ? (
        <div className="row">
          {["pdf", "json", "manifest", "timeline"].map((f) => (
            <a
              className="outline"
              key={f}
              href={"/v1/reports/" + i.id + "/export?format=" + f}
            >
              {f === "manifest" ? "SHA-256 manifest" : f.toUpperCase()} ↓
            </a>
          ))}
        </div>
      ) : (
        "Analyst access required to export"
      )}
    </article>
  );
}
type Story = {
  mode: string;
  summary: string;
  supports: string[];
  timeline: { ts: string; claim: string; edge_ids: string[] }[];
  hypotheses: { text: string; confidence: number; supports: string[] }[];
  unknowns: string[];
  recommended_checks: string[];
};
function Investigator({ i }: { i: Incident }) {
  const [tab, set] = useState("Summary");
  const q = useQuery({
    queryKey: ["story", i.id, i.version],
    queryFn: () => api<Story>("incidents/" + i.id + "/narrative"),
  });
  const s = q.data;
  function refs(ids: string[]) {
    return ids.map((id) => (
      <Link key={id} className="chip" to={"/app/evidence?q=" + id}>
        {id}
      </Link>
    ));
  }
  return (
    <section className="panel">
      <h3>AI investigator</h3>
      {s ? (
        <>
          <small>{s.mode}</small>
          <div className="row">
            {[
              "Summary",
              "Timeline",
              "Hypotheses",
              "Unknowns",
              "Recommended checks",
            ].map((k) => (
              <button
                key={k}
                className={tab === k ? "active" : ""}
                onClick={() => set(k)}
              >
                {k}
              </button>
            ))}
          </div>
          {tab === "Summary" ? (
            <>
              <p>{s.summary}</p>
              {refs(s.supports)}
            </>
          ) : tab === "Timeline" ? (
            s.timeline.map((t) => (
              <p key={t.edge_ids[0]}>
                {stamp(t.ts)} · {t.claim}
                {refs(t.edge_ids)}
              </p>
            ))
          ) : tab === "Hypotheses" ? (
            s.hypotheses.map((h) => (
              <p key={h.text}>
                {h.text} {fmt(h.confidence)}% {refs(h.supports)}
              </p>
            ))
          ) : (
            (tab === "Unknowns" ? s.unknowns : s.recommended_checks).map(
              (t) => <p key={t}>{t}</p>,
            )
          )}
        </>
      ) : q.error ? (
        <button onClick={() => q.refetch()}>Retry narrative</button>
      ) : (
        "Loading…"
      )}
    </section>
  );
}
export function CasePanel({ i, user }: { i: Incident; user: Profile }) {
  const qc = useQueryClient();
  const [msg, set] = useState("");
  const [verdict, pick] = useState("");
  const [note, write] = useState("");
  const c = i.case;
  if (!c) return null;
  const edit = user.role !== "Viewer";
  async function change(body: Record<string, string>) {
    try {
      await api("incidents/" + i.id + "/case", {
        ...body,
        revision: c!.revision,
      });
      set("Saved");
      write("");
      pick("");
      qc.invalidateQueries({ queryKey: ["workspace"] });
    } catch (e) {
      set((e as Error).message);
    }
  }
  const show = (v: string | null) =>
    v === null || v === ""
      ? "none"
      : (VERDICTS as Record<string, string>)[v] || v;
  return (
    <section className="panel">
      <h3>Case</h3>
      <p>
        <strong>{c.state}</strong> ·{" "}
        {c.owner ? "Owner " + c.owner : "Unassigned"}
        {c.verdict && " · " + VERDICTS[c.verdict]}
      </p>
      {edit && (
        <>
          <div className="row">
            {c.owner !== user.name && (
              <button onClick={() => change({ owner: user.name })}>
                Assign to me
              </button>
            )}
            {STATES.filter((s) => s !== c.state && s !== "Resolved").map(
              (s) => (
                <button key={s} onClick={() => change({ state: s })}>
                  {c.state === "Resolved" ? "Reopen as " + s : "Mark " + s}
                </button>
              ),
            )}
          </div>
          {c.state !== "Resolved" && (
            <div className="row">
              <select
                aria-label="Verdict"
                value={verdict}
                onChange={(e) => pick(e.target.value)}
              >
                <option value="">Choose a verdict</option>
                {Object.entries(VERDICTS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
              <button
                disabled={!verdict}
                onClick={() => change({ state: "Resolved", verdict })}
              >
                Resolve
              </button>
            </div>
          )}
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              change({ note });
            }}
          >
            <input
              aria-label="Case note"
              placeholder="Add a note"
              maxLength={1000}
              value={note}
              onChange={(e) => write(e.target.value)}
            />
            <button disabled={!note.trim()}>Add note</button>
          </form>
        </>
      )}
      <p role="status">{msg}</p>
      {c.notes.map((n, k) => (
        <p key={k}>
          <small>
            {stamp(n.at)} · {n.by}
          </small>
          <br />
          {n.text}
        </p>
      ))}
      <details>
        <summary>History ({c.history.length})</summary>
        {c.history.map((h, k) => (
          <p key={k}>
            <small>
              {stamp(h.at)} · {h.by}
            </small>{" "}
            {h.field}: {h.field === "verdict" ? show(h.old) : h.old || "none"} →{" "}
            {h.field === "verdict" ? show(h.new) : h.new || "none"}
          </p>
        ))}
      </details>
    </section>
  );
}
export function Techniques({ i }: { i: Incident }) {
  if (!i.attack?.length) return null;
  return (
    <section className="panel">
      <h3>Techniques</h3>
      <p>
        <small>
          MITRE ATT&CK Enterprise has no physical-access techniques, so physical
          steps carry KAALCHAKRA PHY- tags instead.
        </small>
      </p>
      {i.attack.map((t) => (
        <details key={t.id}>
          <summary>
            {t.url ? (
              <a
                className="tag"
                href={t.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                {t.id}
              </a>
            ) : (
              <code className="tag">{t.id}</code>
            )}{" "}
            {t.name} · {t.tactics.join(", ")}
          </summary>
          <p>
            {t.reason} <small>({t.framework})</small>
          </p>
          {t.events.map((id) => (
            <Link key={id} className="chip" to={"/app/evidence?q=" + id}>
              {id}
            </Link>
          ))}
        </details>
      ))}
    </section>
  );
}
function Analysis({ data, incident, user, page }: Props) {
  const i = data.incidents.find((v) => v.id === incident);
  if (!i) return <h2>Incident not found</h2>;
  return (
    <>
      <small>
        {i.id} • {i.status} • {stamp(i.created)}
      </small>
      <h2>{i.title}</h2>
      <div className="metrics">
        {(
          ["risk", "confidence", "novelty", "tightness", "severity"] as const
        ).map((k) => (
          <div key={k} className="panel">
            <small>{k}</small>
            <strong className={k === "risk" ? i.band : ""}>{fmt(i[k])}</strong>
          </div>
        ))}
      </div>
      <CasePanel i={i} user={user} />
      <Investigator i={i} />
      <div className="panel">
        <h3>Cross-domain evidence</h3>
        {data.edges
          .filter((e) => e.incident === incident && e.type === "FOLLOWED_BY")
          .map((e) => (
            <details key={e.id}>
              <summary>
                {e.source} → {e.target} • {fmt(e.confidence)}%
              </summary>
              <EdgeInfo edge={e} />
            </details>
          ))}
        <details>
          <summary>Decoy decisions</summary>
          <p>
            Two dimensions must exceed 0.3. Passing this gate still requires
            sufficient link confidence.
          </p>
          <pre>{JSON.stringify(data.rejected, null, 2)}</pre>
        </details>
      </div>
      <Techniques i={i} />
      {page !== "intelligence" && <Graph data={data} incident={incident} />}
      <Feed data={data} />
      <Hops data={data} incident={incident} />
      <Exports i={i} user={user} />
    </>
  );
}
function Explorer({ data, page, user }: Props) {
  const [params] = useSearchParams(),
    [q, set] = useState(params.get("q") || ""),
    [source, filter] = useState(""),
    [offset, move] = useState(0),
    [after, since] = useState("");
  const evidence = page === "evidence";
  const query = useQuery({
    queryKey: ["events", data.run, data.seq, q, source, after, offset],
    queryFn: () =>
      api<RecordEvent[]>(
        "events?" +
          new URLSearchParams({
            q,
            source,
            since: after,
            offset: String(offset),
            limit: "40",
          }),
      ),
    enabled: !evidence,
  });
  const edges = data.edges.filter((e) =>
    JSON.stringify(e).toLowerCase().includes(q.toLowerCase()),
  );
  const rows = evidence ? edges.slice(offset, offset + 40) : query.data || [];
  return (
    <section className="panel">
      <div className="row">
        <input
          aria-label="Search"
          value={q}
          placeholder="Search records or entity"
          onChange={(e) => {
            set(e.target.value);
            move(0);
          }}
        />
        {!evidence && (
          <>
            <select
              aria-label="Source"
              onChange={(e) => {
                filter(e.target.value);
                move(0);
              }}
            >
              <option value="">All sources</option>
              <option>physical</option>
              <option>identity</option>
              <option>network</option>
            </select>
            <label>
              Since UTC{" "}
              <input
                type="datetime-local"
                onChange={(e) => {
                  move(0);
                  since(e.target.value);
                }}
              />
            </label>
          </>
        )}
        <button disabled={!offset} onClick={() => move(offset - 40)}>
          Previous
        </button>
        <button disabled={rows.length < 40} onClick={() => move(offset + 40)}>
          Next
        </button>
        {user.role !== "Viewer" && (
          <button
            onClick={async () => {
              await api("evidence/access?action=csv&resource=" + page, {});
              save(
                "rows.csv",
                [
                  "time,reference",
                  ...rows.map(
                    (v) => v.timestamp + "," + ("id" in v ? v.id : v.event_id),
                  ),
                ].join("\n"),
                "text/csv",
              );
            }}
          >
            CSV
          </button>
        )}
      </div>
      {query.isError && <button onClick={() => query.refetch()}>Retry</button>}
      {!rows.length && !query.isFetching && <p>No matching records</p>}
      {rows.map((v) =>
        "id" in v ? (
          <details key={v.id} open={v.id === q}>
            <summary>
              {stamp(v.timestamp)} • {v.type} • {v.source} → {v.target}
            </summary>
            <EdgeInfo edge={v} />
          </details>
        ) : (
          v.timestamp >= after && (
            <details key={v.event_id} open={v.event_id === q}>
              <summary>
                {stamp(v.timestamp)} · {v.source} · {v.action} · {v.target_id} ·{" "}
                {v.event_id}
              </summary>
              <Raw id={v.event_id} />
            </details>
          )
        ),
      )}
    </section>
  );
}
function Simulator({ data: d, user }: Props) {
  const [mode, set] = useState("replay"),
    [scenario, choose] = useState("LAB-7-CLONED-BADGE"),
    [seed, reseed] = useState(7),
    [warp, rewarp] = useState(60),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const qc = useQueryClient();
  const library = useQuery({
    queryKey: ["scenarios"],
    queryFn: () => api<Scenario[]>("simulator/scenarios"),
    enabled: user.role !== "Viewer" && user.demo,
  });
  const spec = library.data?.find((s) => s.name === scenario);
  const continuous = mode === "continuous";
  const live = d.live;
  async function action(k: string) {
    wait(true);
    fail("");
    try {
      await api("simulator/" + k, {});
      await qc.invalidateQueries({ queryKey: ["workspace"] });
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  if (user.role === "Viewer" || !user.demo) return <p>Access denied</p>;
  return (
    <>
      <article className="panel">
        <h3>{d.status} • Synthetic activity</h3>
        <p>
          {continuous
            ? "A simulated clock runs without stopping: daily routines for every generated user, with a few library scenarios each simulated day at their usual time. Incidents close after a quiet spell and old events roll off."
            : scenario === "benign"
              ? "Routine background activity for every generated user, with no attack."
              : (spec?.summary ?? "")}{" "}
          Starting a run archives the current workspace.
        </p>
        {spec && !continuous && (
          <p>
            <small>
              {spec.kind === "control" ? "Control" : "Attack"} · {spec.events}{" "}
              events · expected:{" "}
              {spec.expected.incident
                ? `incident, ${spec.expected.band ?? "any"} band or higher`
                : "no incident"}
              {spec.expected.rules?.length
                ? ` · predictions ${spec.expected.rules.join(", ")}`
                : ""}
              {spec.expected.attack?.length
                ? ` · techniques ${spec.expected.attack.join(", ")}`
                : ""}
            </small>
          </p>
        )}
        <div className="row">
          <select
            aria-label="Scenario"
            value={scenario}
            disabled={continuous}
            onChange={(e) => choose(e.target.value)}
          >
            {(library.data ?? [{ name: "LAB-7-CLONED-BADGE", title: "" }]).map(
              (s) => (
                <option key={s.name} value={s.name}>
                  {s.name}
                </option>
              ),
            )}
            <option value="benign">benign</option>
          </select>
          <input
            aria-label="Seed"
            type="number"
            min={0}
            max={1000000}
            value={seed}
            onChange={(e) =>
              reseed(
                Math.max(0, Math.min(1000000, Number(e.target.value) || 0)),
              )
            }
            style={{ width: "7em" }}
          />
          <button
            type="button"
            title="Random seed picks a new victim and start time"
            onClick={() => reseed(Math.floor(Math.random() * 1000000))}
          >
            random victim
          </button>
          <select aria-label="Mode" onChange={(e) => set(e.target.value)}>
            <option>replay</option>
            <option>live</option>
            <option>stress</option>
            <option>continuous</option>
          </select>
          {(continuous || live) && (
            <select
              aria-label="Time warp"
              value={live?.warp ?? warp}
              onChange={(e) => {
                const v = Number(e.target.value);
                rewarp(v);
                if (live) action("live/warp?value=" + v);
              }}
            >
              {(live?.warps ?? [1, 10, 60, 300]).map((w) => (
                <option key={w} value={w}>
                  {w}×
                </option>
              ))}
            </select>
          )}
          <button
            className="primary"
            disabled={busy}
            onClick={() =>
              action(
                continuous
                  ? "live?seed=" + seed + "&warp=" + warp
                  : "scenarios/" +
                      scenario +
                      "/run?mode=" +
                      mode +
                      "&seed=" +
                      seed,
              )
            }
          >
            Run scenario
          </button>
          {["pause", "resume", "reset"].map((k) => (
            <button
              disabled={
                busy ||
                (k === "pause" && d.status !== "Running") ||
                (k === "resume" && d.status !== "Paused")
              }
              key={k}
              onClick={() => action(k)}
            >
              {k}
            </button>
          ))}
        </div>
        <p role="status">{error}</p>
        <code>
          {d.metrics["Total events"]} processed ·{" "}
          {d.edges.filter((e) => e.type === "FOLLOWED_BY").length} correlations
          · {d.incidents.length} incidents · {d.predictions.length} predictions
        </code>
        {live && (
          <div className="live-log">
            <p>
              <strong>Simulated clock {stamp(live.clock)}</strong> · {live.warp}
              × · keeps {live.retain_hours} h · closes incidents after{" "}
              {live.close_after_minutes} min quiet · {live.upcoming} scenario
              {live.upcoming === 1 ? "" : "s"} scheduled
            </p>
            {live.injected.length > 0 && (
              <ul>
                {[...live.injected].reverse().map((i) => (
                  <li key={i.at + i.name}>
                    <code>{stamp(i.at)}</code> {i.title}{" "}
                    <small>
                      ({i.kind}, seed {i.seed}, {i.events} events)
                    </small>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </article>
      <Feed data={d} />
      <Graph data={d} />
    </>
  );
}
function Feeds() {
  const q = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<Sources>("sources"),
    refetchInterval: 5000,
  });
  const d = q.data;
  if (!d) return null;
  return (
    <>
      <h3>Live feeds</h3>
      {d.sources.map((s) => (
        <p key={s.name}>
          <strong>{s.name}</strong> ·{" "}
          {s.state === "off"
            ? "Off: set its URL variable on the server to pull events"
            : `${s.target} every ${s.interval_seconds} s · ${s.state}${
                s.error ? " (" + s.error + ")" : ""
              } · ${s.total_accepted} events pulled, ${s.accepted} in the last poll${
                s.rejected ? ", " + s.rejected + " rows rejected" : ""
              }${s.last ? " · last poll " + stamp(s.last) : ""}`}
        </p>
      ))}
      {d.sensor.enabled && (
        <p>
          Synthetic sensor gateway on · scenario slots (UTC):{" "}
          {d.sensor.upcoming
            .map(
              (u) =>
                short(u.slot) + " " + u.scenario + (u.done ? " (done)" : ""),
            )
            .join(" · ")}
        </p>
      )}
    </>
  );
}
function Hooks() {
  const q = useQuery({
    queryKey: ["webhooks"],
    queryFn: () => api<Webhooks>("webhooks"),
    refetchInterval: 5000,
  });
  const [msg, set] = useState("");
  const h = q.data;
  if (!h) return null;
  return (
    <>
      <h3>Incident webhooks</h3>
      {h.enabled ? (
        <>
          <p>
            Sending to {h.target} for {h.band} and above ·{" "}
            {h.signed ? "Signed (HMAC-SHA256)" : "Unsigned: set WEBHOOK_SECRET"}
            {h.pending > 0 && " · " + h.pending + " pending"}
          </p>
          <button
            onClick={async () => {
              try {
                await api("webhooks/test", {});
                set("Test queued");
                setTimeout(() => q.refetch(), 1500);
              } catch (e) {
                set((e as Error).message);
              }
            }}
          >
            Send test
          </button>
          <p role="status">{msg}</p>
          {h.recent.length > 0 && (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {["Event", "Incident", "Result", "Attempts", "Sent"].map(
                      (k) => (
                        <th key={k}>{k}</th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {h.recent.map((d) => (
                    <tr key={d.id}>
                      <td>{d.type}</td>
                      <td>{d.incident || "none"}</td>
                      <td>
                        {d.ok ? "Delivered " + d.result : "Failed " + d.result}
                      </td>
                      <td>{d.attempts}</td>
                      <td>{stamp(d.at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : (
        <p>
          Off. Set WEBHOOK_URL (and WEBHOOK_SECRET) on the server to alert a
          chat channel or automation tool.
        </p>
      )}
    </>
  );
}
function Admin({ page, user }: Props) {
  const logs = page === "audit",
    allowed = user.role === "Admin";
  const q = useQuery({
    queryKey: [page],
    queryFn: () => api(logs ? "audit" : "config"),
    enabled: !logs || allowed,
  });
  const [msg, set] = useState("");
  if (logs && !allowed) return <p>Access denied</p>;
  async function submit(f: HTMLFormElement) {
    const v = Object.fromEntries(new FormData(f));
    try {
      await (v.username
        ? api("users?role=" + v.role, {
            username: v.username,
            password: v.password,
          })
        : api("config?link=" + v.link + "&incident=" + v.incident, {}));
      set("Saved");
      f.reset();
      q.refetch();
    } catch (e) {
      set(String(e));
    }
  }
  return (
    <>
      <div className="panel">
        {!logs && (
          <>
            <h3>
              {user.name} · {user.role}
            </h3>
            <button
              onClick={() => {
                document.body.classList.toggle("contrast");
                localStorage.contrast = String(
                  document.body.classList.contains("contrast"),
                );
              }}
            >
              Toggle high contrast
            </button>
            {user.role !== "Viewer" && <Feeds />}
            {allowed && (
              <>
                <h3>Create or update user</h3>
                <form
                  className="row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submit(e.currentTarget);
                  }}
                >
                  <input name="username" placeholder="Username" required />
                  <input
                    name="password"
                    type="password"
                    placeholder="New password"
                    minLength={8}
                    required
                  />
                  <select name="role">
                    <option>Viewer</option>
                    <option>Analyst</option>
                    <option>Admin</option>
                  </select>
                  <button>Save user</button>
                </form>
                <h3>Runtime thresholds</h3>
                <form
                  className="row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submit(e.currentTarget);
                  }}
                >
                  {["link", "incident"].map((k) => (
                    <input
                      type="number"
                      key={k}
                      name={k}
                      min="0"
                      max="100"
                      placeholder={k}
                      required
                    />
                  ))}
                  <button>Apply</button>
                </form>
                <p>{msg}</p>
                <Hooks />
              </>
            )}
          </>
        )}
        {q.error ? (
          <button onClick={() => q.refetch()}>Retry</button>
        ) : logs && Array.isArray(q.data) ? (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {["Actor", "Action", "Resource", "Timestamp"].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {q.data.map((v) => (
                  <tr key={v.id}>
                    <td>{v.actor}</td>
                    <td>{v.action}</td>
                    <td>{v.resource}</td>
                    <td>{stamp(v.ts)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <pre>{JSON.stringify(q.data, null, 2)}</pre>
        )}
      </div>
      {!logs && <ShlokaExperience />}
    </>
  );
}
export function Views(props: Props) {
  const { page, data, incident, user } = props;
  const { incidentId } = useParams();
  if (incidentId) return <Analysis {...props} incident={incidentId} />;
  if (
    !data.incidents.length &&
    ["predictions", "intelligence", "incidents", "reports"].includes(page)
  )
    return (
      <p>
        No active incidents. <Link to="/app/simulator">Open simulator →</Link>
      </p>
    );
  switch (page) {
    case "overview":
      return <Overview {...props} />;
    case "intelligence":
      return <Analysis {...props} />;
    case "graph":
    case "timeline":
      return (
        <Graph data={data} incident={incident} timeline={page === "timeline"} />
      );
    case "incidents":
      return <Cases data={data} />;
    case "predictions":
      return <Hops data={data} incident={incident} />;
    case "events":
    case "evidence":
      return <Explorer {...props} />;
    case "reports":
      return data.incidents.map((i) => (
        <Exports key={i.id} i={i} user={user} />
      ));
    case "simulator":
      return <Simulator {...props} />;
    case "settings":
    case "audit":
      return <Admin {...props} />;
    default:
      return <Link to="/app">Page not found · Return to overview</Link>;
  }
}
