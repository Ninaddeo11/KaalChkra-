import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Edge, type RecordEvent, stamp, fmt, save } from "./api";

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
