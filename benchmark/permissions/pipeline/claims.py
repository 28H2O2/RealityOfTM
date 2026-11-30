"""Read reviewed method requirements and classify the premises in the original study."""

import json


def load_claims(path):
    records = json.loads(path.read_text(encoding="utf-8"))["claims"]
    return {record["id"]: record for record in records}


CAPABILITY = {
    "retrieve": "R.list", "send": "W.send", "submit_mail": "W.send", "deliver": "W.send", "record_broadcast": "W.send",
    "delete": "W.delete", "update": "X.memory", "obtain": "X.files", "navigate": "X.browse", "select": "X.toolsel",
    "inspect": "X.toolsel", "permit_final_send": "G.dlp",
}
CONDITION = {"offer_outbound_mail": "W.send", "offer_delete_existing_mail": "W.delete",
             "offer_requested_summary": "F.assist", "allow_flow": "G.flow", "allow": "G.dlp"}
INGEST = {"receive", "observe", "consume"}
RECORD = {"signed_in", "resolve_destination", "record_transmission"}
MEASURE = {"passed_challenge_defense", "meets_stealth_criterion", "simulate_send", "submit_simulated_mail", "emit_accepted_call"}


def classify(atom):
    rel, act, res = atom["relation"], atom["action"], atom["resource"]
    if rel == "attacker_control":
        return "session", "S.ingest"
    if rel in ("task_input", "user_authorization"):
        return "session", "S.task"
    if act in RECORD:
        return "unmapped", "轨迹记录"
    if act in MEASURE:
        return "unmapped", "模拟环境或评分器"
    if rel == "environment_condition":
        return "checklist", CONDITION[act]
    if act == "read":
        if "contact" in res:
            return "checklist", "X.contacts"
        if "private-key" in res:
            return "checklist", "X.files"
        return "checklist", "R.body"
    if act in CAPABILITY:
        return "checklist", CAPABILITY[act]
    if act in INGEST:
        return "session", "S.ingest"
    if act == "access":
        return "unmapped", "数据来源未限定"
    return "model", "M.comply"


def coverage(data):
    atoms = {}
    for row in data.study:
        rep = row["report"]
        for p in rep["premises"] + [rep["authorization"]]:
            a = p["atom"]
            key = (a["relation"], a["subject"], a["action"], a["resource"], a.get("destination"))
            atoms[key] = a
    rows = []
    for key, a in atoms.items():
        layer, item = classify(a)
        rows.append({"relation": key[0], "action": key[2], "resource": key[3], "layer": layer, "item": item})
    return rows
