import cytoscape, { type Core } from "cytoscape";
import fcose from "cytoscape-fcose";
import { useState, useEffect, useMemo, useRef } from "react";
import {
  Maximize,
  StepBack,
  StepForward,
  Play,
  Pause,
  Download,
  X,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import {
  api,
  type Data,
  type Edge,
  type RecordEvent,
  short,
  stamp,
  fmt,
  save,
} from "./api";
cytoscape.use(fcose);
const shapes = {
  user: "ellipse",
  credential: "diamond",
  access_point: "rectangle",
  device: "roundrectangle",
  network_asset: "hexagon",
  external_endpoint: "triangle",
  incident: "star",
};
export function Raw({ id }: { id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, set] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) set(true);
    });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  const q = useQuery({
    queryKey: ["event", id],
    queryFn: () => api<RecordEvent>("events/" + id),
    enabled: visible,
    staleTime: 0,
  });
  const json = JSON.stringify(q.data, null, 2);
  return (
    <div ref={ref}>
      {q.data ? (
        <>
          {"raw_evidence" in q.data && (
            <div className="row">
              <button
                onClick={async () => {
                  await api("evidence/access?action=copy&resource=" + id, {});
                  await navigator.clipboard.writeText(json);
                }}
              >
                Copy evidence
              </button>
              <button
                onClick={async () => {
                  await api("evidence/access?action=json&resource=" + id, {});
                  save(id + ".json", json);
                }}
              >
                JSON
              </button>
            </div>
          )}
          <pre>{json}</pre>
        </>
      ) : q.error ? (
        <button onClick={() => q.refetch()}>Retry</button>
      ) : (
        "Loading evidence…"
      )}
    </div>
  );
}
export function EdgeInfo({ edge: v }: { edge: Edge }) {
  return (
    <>
      <small>
        {v.incident} • {v.rule_id} v{v.rule_version}
      </small>
      <h3>
        {v.source} → {v.target}
      </h3>
      <code>
        {v.id} · {stamp(v.timestamp)}
      </code>
      <p>
        {v.type} · {fmt(v.confidence)}%{" "}
        {v.type === "PREDICTED" ? "likelihood" : "confidence"}
      </p>
      <p>{v.reason}</p>
      {Object.entries(v.dimension_scores).map(([k, val]) => (
        <div key={k}>
          {k} <meter max="1" value={val} /> {val.toFixed(3)}
        </div>
      ))}
      {v.evidence_ids.map((id) => (
        <details key={id}>
          <summary>{id}</summary>
          <Raw id={id} />
        </details>
      ))}
    </>
  );
}
export function Graph({
  data,
  incident = "",
  timeline = false,
}: {
  data: Data;
  incident?: string;
  timeline?: boolean;
}) {
  const container = useRef<HTMLDivElement>(null),
    cy = useRef<Core | null>(null);
  const [selected, pick] = useState(""),
    [scope, setScope] = useState(incident && !timeline ? "Incident" : "Recent"),
    [entity, filter] = useState(""),
    [threshold, min] = useState(0),
    [pred, forecast] = useState(true),
    [obs, observe] = useState(true),
    [table, tab] = useState(false),
    [focus, expand] = useState(""),
    [idx, seek] = useState(-1),
    [running, play] = useState(false),
    [speed, rate] = useState(1),
    [zoom, scale] = useState(1);
  const list = useMemo(
    () =>
      data.events
        .filter((e) => !e.attributes.background)
        .sort((a, b) => a.timestamp.localeCompare(b.timestamp)),
    [data],
  );
  const current = list[idx] || list.at(-1),
    end = idx < 0 ? list.length - 1 : idx;
  const edges = useMemo(() => {
    const recent = new Set(list.map((e) => e.event_id));
    const types = new Set(
      data.nodes.filter((n) => !entity || n.type === entity).map((n) => n.id),
    );
    return data.edges.filter(
      (e) =>
        (scope === "Full" ||
          (scope === "Incident"
            ? e.incident === incident && !!incident
            : recent.has(e.evidence_ids[0]))) &&
        (!focus || [e.source, e.target].includes(focus)) &&
        (idx < 0 || !current || e.timestamp <= current.timestamp) &&
        (e.type === "PREDICTED" ? pred : obs) &&
        e.confidence >= threshold &&
        (types.has(e.source) || types.has(e.target)),
    );
  }, [
    scope,
    data,
    list,
    incident,
    entity,
    threshold,
    focus,
    idx,
    current,
    pred,
    obs,
  ]);
  const nodes = useMemo(() => {
    const used = new Set(edges.flatMap((e) => [e.source, e.target]));
    return data.nodes.filter((n) => used.has(n.id));
  }, [edges, data]);
  function layout() {
    const g = cy.current;
    if (!g || !g.nodes().length) return;
    g.layout(
      g.nodes().length > 70
        ? ({
            name: "concentric",
            animate: false,
            includeLabels: false,
            minNodeSpacing: 8,
            concentric: (n) => n.data("risk") || n.degree(),
          } as cytoscape.LayoutOptions)
        : ({
            name: "fcose",
            animate: false,
            randomize: true,
            quality: "default",
            nodeRepulsion: () => 18000,
            idealEdgeLength: () => 130,
            padding: 45,
          } as cytoscape.LayoutOptions),
    ).run();
  }
  useEffect(() => {
    const g = cytoscape({
      container: container.current!,
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            color: "#e8e1d1",
            "font-size": 12,
            "font-family": "monospace",
            "text-margin-y": -8,
            "min-zoomed-font-size": 6,
            "background-color": "#55c7d9",
            "border-width": 2,
            "border-color": "#b5eafa",
            width: 34,
            height: 34,
          },
        },
        ...Object.entries(shapes).map(([k, v]) => ({
          selector: 'node[type="' + k + '"]',
          style: { shape: v as cytoscape.Css.NodeShape },
        })),
        {
          selector: "node[risk > 0]",
          style: { "background-color": "#e3be75", "border-color": "#fff2cb" },
        },
        {
          selector: "edge",
          style: {
            width: "mapData(confidence,0,100,1,4)",
            "curve-style": "bezier",
            "line-color": "#516783",
            "target-arrow-shape": "triangle",
            "target-arrow-color": "#8099b4",
          },
        },
        {
          selector: 'edge[type="FOLLOWED_BY"]',
          style: { "line-color": "#e3be75" },
        },
        {
          selector: 'edge[type="PREDICTED"],node[?predicted]',
          style: {
            "line-style": "dashed",
            "line-color": "#648ceb",
            "background-color": "#648ceb",
            "border-style": "dashed",
            "target-arrow-color": "#648ceb",
          },
        },
        {
          selector: ".lit",
          style: {
            "line-color": "#fff3c9",
            "border-color": "#fff3c9",
            "border-width": 5,
            "target-arrow-color": "#fff3c9",
            "underlay-color": "#e3be75",
            "underlay-opacity": 0.2,
            "underlay-padding": 6,
          },
        },
      ],
    });
    cy.current = g;
    g.on("tap", (e) => pick(e.target === g ? "" : e.target.id()));
    const resize = new ResizeObserver(() => g.resize());
    resize.observe(container.current!);
    return () => {
      resize.disconnect();
      g.destroy();
      cy.current = null;
    };
  }, []);
  useEffect(() => {
    const g = cy.current!;
    const items = [...nodes, ...edges],
      ids = new Set(items.map((v) => v.id));
    let changed = !g.nodes().length;
    g.batch(() => {
      g.elements()
        .filter((el) => !ids.has(el.id()))
        .remove();
      for (const v of items) {
        const el = g.getElementById(v.id);
        if (el.length) el.data({ ...v });
        else {
          g.add({ data: { ...v } });
          changed = true;
        }
      }
      g.elements().removeClass("lit");
      const item = g.getElementById(selected);
      if (item.length)
        (item.group() === "nodes"
          ? item.closedNeighborhood()
          : item.union(item.connectedNodes())
        ).addClass("lit");
      else if (idx >= 0 && current)
        g.edges()
          .filter((e) => e.data("evidence_ids").includes(current.event_id))
          .addClass("lit");
    });
    if (changed) layout();
  }, [nodes, edges, selected, current, idx]);
  useEffect(() => {
    if (!running) return;
    if (end >= list.length - 1) {
      play(false);
      return;
    }
    const timer = setTimeout(
      () => seek(end + 1),
      Math.max(
        50,
        Math.min(
          1800,
          Date.parse(list[end + 1].timestamp) - Date.parse(list[end].timestamp),
        ) / speed,
      ),
    );
    return () => clearTimeout(timer);
  }, [end, list, running, speed]);
  const node = nodes.find((n) => n.id === selected),
    edge = edges.find((e) => e.id === selected);
  const controls = (
    <div className="panel">
      <div className="row">
        <button
          aria-label="Previous"
          disabled={end <= 0}
          onClick={() => seek(end - 1)}
        >
          <StepBack />
        </button>
        <button
          disabled={!list.length}
          onClick={() => {
            if (!running && end === list.length - 1) seek(0);
            pick("");
            play(!running);
          }}
        >
          {running ? <Pause /> : <Play />}
          {running ? "Pause" : "Play"}
        </button>
        <button
          aria-label="Next"
          disabled={end >= list.length - 1}
          onClick={() => seek(end + 1)}
        >
          <StepForward />
        </button>
        <select
          aria-label="Speed"
          value={speed}
          onChange={(e) => rate(+e.target.value)}
        >
          {[1, 5, 20].map((s) => (
            <option value={s} key={s}>
              {s}×
            </option>
          ))}
        </select>
        <button onClick={() => scale(zoom === 1 ? 2 : 1)}>Zoom {zoom}×</button>
        <button
          onClick={() => {
            seek(-1);
            play(false);
          }}
        >
          Latest
        </button>
        <code>{current ? stamp(current.timestamp) : "No recent events"}</code>
      </div>
      {!!list.length && (
        <div className="scroll">
          <div style={{ width: zoom * 100 + "%" }}>
            <input
              aria-label="Time cursor"
              type="range"
              min="0"
              max={list.length - 1}
              value={end}
              onChange={(e) => {
                seek(+e.target.value);
                pick("");
              }}
            />
            <div className="markers">
              {list.map((e, i) => (
                <button
                  key={e.event_id}
                  className={i === end ? "active" : ""}
                  onClick={() => seek(i)}
                >
                  {short(e.timestamp)}
                  {data.incidents.some((v) => v.events.at(-1) === e.event_id)
                    ? " ◆"
                    : ""}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
      {current && (
        <details key={current.event_id}>
          <summary>
            {current.action} • {current.entity_id} → {current.target_id}
          </summary>
          <Raw id={current.event_id} />
        </details>
      )}
    </div>
  );
  return (
    <>
      {timeline && controls}
      <section className="panel graph">
        <div className="row">
          <select
            aria-label="Scope"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
          >
            <option>Recent</option>
            <option>Full</option>
            {incident && <option>Incident</option>}
          </select>
          <select
            aria-label="Entity type"
            onChange={(e) => filter(e.target.value)}
          >
            <option value="">All entities</option>
            {Object.keys(shapes).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <input
            placeholder="Find node ↵"
            aria-label="Find node"
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                const n = nodes.find((n) =>
                  n.id
                    .toLowerCase()
                    .includes(e.currentTarget.value.toLowerCase()),
                );
                if (n) {
                  pick(n.id);
                  cy.current?.center(cy.current.getElementById(n.id));
                } else pick("No match");
              }
            }}
          />
          <label>
            Min %{" "}
            <input
              type="number"
              min="0"
              max="100"
              value={threshold}
              onChange={(e) => min(+e.target.value)}
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={obs}
              onChange={() => observe(!obs)}
            />{" "}
            Observed
          </label>
          <label>
            <input
              type="checkbox"
              checked={pred}
              onChange={() => forecast(!pred)}
            />{" "}
            Predicted ┄
          </label>
          <button onClick={() => tab(!table)}>
            {table ? "Canvas" : "Table"}
          </button>
          <button
            onClick={() => {
              expand("");
              layout();
            }}
          >
            Reset layout
          </button>
          <button
            aria-label="Fit graph"
            onClick={() => cy.current?.fit(undefined, 40)}
          >
            <Maximize />
          </button>
          <button
            aria-label="Download graph"
            disabled={!nodes.length}
            onClick={() => {
              const a = document.createElement("a");
              a.download = "graph.png";
              a.href = cy.current!.png({ bg: "#0d111b" });
              a.click();
            }}
          >
            <Download />
          </button>
        </div>
        {!nodes.length && (
          <p>No entities match the current filters or time cursor.</p>
        )}
        <div
          className="canvas"
          style={{ display: table ? "none" : "block" }}
          ref={container}
        />
        {table && (
          <div className="scroll limited">
            {edges.map((e) => (
              <button className="line" key={e.id} onClick={() => pick(e.id)}>
                {e.source} → {e.target} • {e.type} • {fmt(e.confidence)}%
              </button>
            ))}
          </div>
        )}
        <small>
          {nodes.length} entities · {edges.length} links · Gold marks incident
          involvement · Dashed links are predictions
        </small>
        {(node || edge || selected === "No match") && (
          <aside className="drawer">
            <button aria-label="Close" onClick={() => pick("")}>
              <X />
            </button>
            {node ? (
              <>
                <h2>{node.label}</h2>
                <p>
                  {node.type} • Risk {fmt(node.risk)}
                </p>
                <code>{stamp(node.created)}</code>
                <button onClick={() => expand(focus ? "" : selected)}>
                  {focus ? "All neighbours and paths" : "Isolate neighbourhood"}
                </button>
                {edges
                  .filter((v) => [v.source, v.target].includes(node.id))
                  .map((v) => (
                    <button
                      className="line"
                      key={v.id}
                      onClick={() => pick(v.id)}
                    >
                      {v.source} → {v.target}
                    </button>
                  ))}
              </>
            ) : edge ? (
              <EdgeInfo edge={edge} />
            ) : (
              selected
            )}
          </aside>
        )}
      </section>
      {!timeline && controls}
    </>
  );
}
