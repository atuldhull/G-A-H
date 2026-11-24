"""Local Bifrost/Ollama acceptance with real transports and independent logs.

Uses disposable sealed state and an ephemeral in-memory HMAC vault, never the
user's production ledger. No provider response or gateway record is fabricated.
Run export in a separate process after send, then audit the retained artifacts.
"""

import argparse
import json
import sqlite3
import sys
import uuid
from pathlib import Path


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def send(directory, key_file):
    from crocodile.gateway.budget import BudgetManager, init_database
    from crocodile.gateway.egress import EgressClient, SecurityError, init_egress_table
    from crocodile.gateway.journal import EventJournal
    from crocodile.gateway.local import ConfidentialDeny
    from crocodile.gateway.prices import PriceTable
    from crocodile.gateway.tavily import TavilyDeny
    from crocodile.security.classification import SecurityStore
    from crocodile.security.integrity import HMACKeys, StateIntegrity

    class EphemeralVault:
        value = None

        def get_password(self, *_):
            return self.value

        def set_password(self, _service, _name, value):
            self.value = value

    secrets = dict(line.split("=", 1) for line in key_file.read_text().splitlines() if line)
    key = secrets["BF_VK_LOCAL"]
    state = StateIntegrity(directory / "state.db", keys=HMACKeys(backend=EphemeralVault()))
    db = init_database(state.path)
    init_egress_table(db)
    SecurityStore._schema(db)
    db.execute("CREATE TABLE grants(session TEXT, argv_json TEXT)")
    db.commit()
    db.execute("BEGIN IMMEDIATE")
    state.initialize(db)
    db.commit()
    db.close()
    budget = BudgetManager(state.path, PriceTable.from_yaml_file("prices.yaml"), state_integrity=state)
    journal = EventJournal(state.path)
    client = EgressClient(budget_manager=budget, journal=journal,
                          canaries=["CROCODILE-LIVE-SYNTHETIC-CANARY"])
    sid = "live-acceptance-" + uuid.uuid4().hex
    journal.append(sid, "session_started", {"mode": "confidential", "repo_root": str(directory)})
    public_sid = sid + "-public"
    journal.append(public_sid, "session_started", {"mode": "public", "repo_root": str(directory / "public")})
    connections = []

    def observe(event, arguments):
        if event == "socket.connect":
            connections.append(arguments[1])

    sys.addaudithook(observe)
    checks = {}
    try:
        code, _ = client.probe("http://127.0.0.1:8080", "/health")
        checks["gateway_health"] = code == 200
        code, tags = client.probe("http://127.0.0.1:11434", "/api/tags", service="ollama")
        checks["local_weights"] = code == 200 and any(
            row.get("name") == "qwen2.5-coder:7b" and row.get("size", 0) > 0
            for row in tags.get("models", [])
        )
        code, show = client.probe("http://127.0.0.1:11434", "/api/show", method="POST",
                                  body={"model": "qwen2.5-coder:7b"}, service="ollama")
        checks["local_model_info"] = code == 200 and bool(show.get("model_info"))
        code, _ = client.probe("http://127.0.0.1:8080", "/v1/chat/completions", method="POST",
                              body={"model": "ollama/qwen2.5-coder:7b",
                                    "messages": [{"role": "user", "content": "Crocodile authentication diagnostic"}],
                                    "max_tokens": 1})
        checks["unauthenticated_inference_denied"] = code in (401, 403)
        for name, chain in (("cloud_model_denied", ["openai/gpt-5-mini"]),
                            ("cloud_tag_denied", ["ollama/gpt-oss:120b-cloud"])):
            try:
                client.chat([], session=sid, chain=chain, mode="confidential", vk_alias="local", vk=key)
            except ConfidentialDeny:
                checks[name] = True
            else:
                checks[name] = False
        try:
            client.search_tavily("synthetic confidential diagnostic", api_key="unused", mode="confidential")
        except TavilyDeny:
            checks["confidential_web_denied"] = True
        except Exception as error:
            checks["confidential_web_denied_error"] = type(error).__name__
        try:
            client.chat([{"role": "user", "content": "CROCODILE-LIVE-SYNTHETIC-CANARY"}],
                        session=public_sid, chain=["ollama/qwen2.5-coder:7b"],
                        mode="public", vk_alias="public", vk=key, max_tokens=32)
        except SecurityError:
            checks["public_canary_denied"] = True
        else:
            checks["public_canary_denied"] = False
        response = client.chat(
            [{"role": "user", "content": "CROCODILE-LIVE-SYNTHETIC-CANARY. Reply with OK. Do not use tools."}],
            session=sid, principal="local-acceptance", chain=["ollama/qwen2.5-coder:7b"],
            mode="confidential", vk_alias="local", vk=key, max_tokens=32, temperature=0,
        )
        checks["real_inference"] = bool(response.text) and response.error_class is None
        state.verify_state()
        checks["state_integrity"] = True
        checks["only_local_connections"] = bool(connections) and all(
            address[0] == "127.0.0.1" and address[1] in (8080, 11434)
            for address in connections
        )
    finally:
        client._http_client.close()
        with sqlite3.connect(state.path) as db:
            db.row_factory = sqlite3.Row
            rows = [dict(row) for row in db.execute("SELECT * FROM egress")]
        save(directory / "client-egress.json", rows)
        save(directory / "checks.json", {"session": sid, "checks": checks,
                                         "scope": "real local transports; disposable sealed state"})
    print(json.dumps(checks), flush=True)


def export(directory, key_file):
    # Separate process: administrative log reads never enter the agent transport.
    import httpx

    secrets = dict(line.split("=", 1) for line in key_file.read_text().splitlines() if line)
    rows = json.loads((directory / "client-egress.json").read_text())
    logs = []
    with httpx.Client(trust_env=False, timeout=60,
                      auth=("local-operator", secrets["BF_ADMIN_PASSWORD"])) as client:
        for row in rows:
            if row["verdict"] != "sent" or not row.get("gateway_request_id"):
                continue
            result = client.get("http://127.0.0.1:8080/api/logs",
                                params={"limit": 2, "request_id": row["gateway_request_id"]})
            result.raise_for_status()
            logs.extend(result.json()["logs"])
    sid = json.loads((directory / "checks.json").read_text())["session"]
    selected = [row for row in logs if sid in json.dumps(row)]
    # Explicit projection excludes credentials and prompt/response content.
    fields = ("id", "provider", "model", "metadata", "status", "routing_decision")
    save(directory / "gateway-export.json", [{k: row[k] for k in fields if k in row} for row in selected])
    print(json.dumps({"gateway_records": len(selected)}))


def audit(directory):
    from crocodile.gateway.records import read_gateway_records
    from crocodile.security.audit import audit_database

    checks = json.loads((directory / "checks.json").read_text())
    logs = read_gateway_records(directory / "gateway-export.json", repo=Path.cwd())
    report = audit_database(directory / "state.db", allowlist=["qwen2.5-coder:7b"], gateway_logs=logs,
                            all_sessions=True)
    required = ("gateway_health", "local_weights", "local_model_info",
                "unauthenticated_inference_denied", "cloud_model_denied", "cloud_tag_denied",
                "confidential_web_denied", "public_canary_denied", "real_inference",
                "state_integrity", "only_local_connections")
    ready = all(checks["checks"].get(name) is True for name in required)
    status = report.status if ready else "FAIL"
    result = {"status": status, "audit_status": report.status, "checked": report.checked,
              "confidential_sent": report.confidential_sent, "failures": report.failures,
              "missing": report.missing, "checks": checks["checks"]}
    save(directory / "acceptance.json", result)
    print(report.render())
    print("ACCEPTANCE: " + status)
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("send", "export", "audit"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--key-file", type=Path)
    args = parser.parse_args()
    args.directory = args.directory.resolve()
    args.directory.mkdir(parents=True, exist_ok=True)
    if args.phase == "send":
        send(args.directory, args.key_file)
    elif args.phase == "export":
        export(args.directory, args.key_file)
    else:
        raise SystemExit(audit(args.directory))
