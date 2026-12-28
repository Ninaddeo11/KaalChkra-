import json
import os
from functools import lru_cache
from io import BytesIO

import httpx
from pydantic import BaseModel, ValidationError
from reportlab.pdfgen.canvas import Canvas

from .events import digest


class Selection(BaseModel):
    edge_ids: list[str]


def validate(ids, allowed):
    if set(ids) != set(allowed) or len(ids) != len(allowed):
        raise ValueError("Invalid evidence")


@lru_cache(maxsize=128)
def narrative(version, serialized):
    edges = json.loads(serialized)
    by_id = {v["id"]: v for v in edges}
    ids = list(by_id)
    mode = "Offline • evidence template"
    if os.getenv("INVESTIGATOR_URL"):
        try:
            response = httpx.post(
                os.environ["INVESTIGATOR_URL"],
                json={
                    "task": "Rank supplied evidence by importance. Return only edge_ids, each once.",
                    "edges": edges,
                },
                timeout=4,
            )
            response.raise_for_status()
            order = Selection.model_validate(response.json()).edge_ids
            validate(order, ids)
            ids = order
            mode = "AI-ranked evidence"
        except (httpx.HTTPError, ValidationError, ValueError):
            mode = "Model unavailable • evidence template"
    links = [v for v in edges if v["type"] == "FOLLOWED_BY"]
    return dict(
        mode=mode,
        summary=f"{len(links)} temporal correlations connect {links[0]['source']} to {links[-1]['target']}. Correlation alone cannot establish who acted.",
        supports=ids,
        timeline=[
            dict(
                ts=v["timestamp"],
                claim=f"{v['source']} → {v['target']} · {v['reason']}",
                edge_ids=[v["id"]],
            )
            for v in sorted(edges, key=lambda v: v["timestamp"])
        ],
        hypotheses=[
            dict(
                text="These actions may represent a single sequence.",
                confidence=min(v["confidence"] for v in links),
                supports=[v["id"] for v in links],
            )
        ],
        unknowns=["Operator identity and intent remain unverified."],
        recommended_checks=[
            "Verify asset custody and authorisation against the original records.",
            "Compare observed activity with the normal access window.",
        ],
    )


def report(g, records, inc):
    edges = [v for v in g["edges"] if v["incident"] == inc["id"]]
    observed = [v for v in edges if v["type"] != "PREDICTED"]
    events = [v for v in records if v["event_id"] in inc["events"]]
    return dict(
        incident=inc,
        events=events,
        edges=edges,
        manifest={v["event_id"]: digest(v["raw_evidence"]) for v in events},
        narrative=narrative(inc["version"], json.dumps(observed)),
    )


def pdf(data):
    out = BytesIO()
    page = Canvas(out)
    page.setTitle("Kaalchakra investigation")
    i = data["incident"]
    lines = [
        "KAALCHAKRA   /   INCIDENT REPORT",
        i["id"] + "    " + i["title"],
        f"{i['band']}    Risk {i['risk']:.2f}    Confidence {i['confidence']:.2f}",
        data["narrative"]["summary"],
        *(
            f"{t['id']}  {t['name']}  ({', '.join(t['tactics'])})"
            for t in i.get("attack", [])
        ),
        "Timeline (UTC)",
    ]
    for v in data["events"]:
        lines.extend(
            [
                v["timestamp"] + "   " + v["action"] + "   " + v["target_id"],
                v["event_id"] + "  SHA256 " + data["manifest"][v["event_id"]],
            ]
        )
    lines.extend(
        v["id"] + "   " + v["type"] + "   " + v["source"] + " -> " + v["target"]
        for v in data["edges"]
    )
    y = 780
    for line in lines:
        for k in range(0, len(line), 94):
            page.setFont("Courier", 9)
            page.drawString(38, y, line[k : k + 94])
            y -= 19
            if y < 45:
                page.showPage()
                y = 780
    page.save()
    return out.getvalue()
