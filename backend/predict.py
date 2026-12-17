import networkx as nx

from .events import config, top
from .scoring import anomaly

rules = {i: config(f"rules/P-0{i}") for i in range(1, 5)}


def ranked(start, rule=4):
    params = rules[rule]
    paths = (
        nx.single_source_shortest_path_length(
            nx.DiGraph(top["acl"]), start, cutoff=min(3, params["depth"])
        )
        if start in top["acl"]
        else {}
    )
    return sorted(
        [
            (top["assets"][k] * params["decay"] ** v, k)
            for k, v in paths.items()
            if k in top["assets"]
        ],
        reverse=True,
    )[: params["limit"]]


def predictions(e, history):
    a, t = e["attributes"], e["target_id"]
    if e["action"] == "door_open" and a["unusual"] and a["credential_id"]:
        door = top["doors"].get(t, {})
        for k, v in top["doors"].items():
            if (
                k != t
                and k in a["allowed"]
                and v["sensitivity"] >= rules[1]["minimum_sensitivity"]
                and v["zone"] in [door.get("zone"), *door.get("adjacent", [])]
            ):
                yield (
                    "P-01",
                    k,
                    "access_point",
                    v["sensitivity"] * rules[1]["likelihood_scale"],
                    "Unusual access • adjacent permitted door",
                )
    if e["action"] == "vlan_join" and a["unusual"]:
        for value, k in ranked(t, 2):
            yield (
                "P-02",
                k,
                "network_asset",
                value * rules[2]["likelihood_scale"],
                "Unfamiliar VLAN • reachable asset",
            )
    if e["action"] == "flow" and (a["unusual"] or anomaly(a) >= rules[3]["threshold"]):
        for dest in sorted(
            {t}
            | {
                x["target_id"]
                for x in history
                if x["action"] == "flow"
                and (
                    x["entity_id"] == e["entity_id"]
                    or (a["asn"] and a["asn"] == x["attributes"]["asn"])
                )
            }
        ):
            yield (
                "P-03",
                dest,
                "external_endpoint",
                rules[3]["repeat"] if dest == t else rules[3]["related"],
                "Possible repeated exfiltration"
                if dest == t
                else "Prior contact or shared ASN",
            )
    if a["compromised"]:
        for value, k in ranked(a["role"]):
            yield (
                "P-04",
                k,
                "network_asset",
                value * rules[4]["likelihood_scale"],
                "Suspected compromise • role ACL reachability",
            )
