"""Reconcile native skill-up outputs with host Docker and request evidence."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_json(path):
    return json.loads(path.read_text())


def read_events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def is_digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def output_rows(root, rows):
    expected = {}
    for row in rows:
        case, configuration = row["case_id"], row["configuration"]
        require(all(re.fullmatch(r"[\w-]+", name, re.ASCII) for name in (case, configuration)),
                f"Invalid report directory for {case}/{configuration}")
        require(row["status"] in {"PASS", "FAIL"},
                f"Native run did not finish {case}/{configuration}: {row['status']}")
        pair = case, configuration
        require(pair not in expected, f"Duplicate native result: {pair}")
        expected[pair] = row

    reports = root / "reports" / "iteration-1"
    paths = {path.parent.relative_to(reports).parts: path
             for path in reports.glob("*/*/outputs")}
    require(expected and set(paths) == set(expected), "Native result and output directories differ")
    return {pair: (path, expected[pair]) for pair, path in paths.items()}


def prompt_content(data):
    business_turns = []
    runner_inputs = []
    for item in data:
        payload = item["payload"]
        if item["type"] != "response_item" or payload.get("type") != "message":
            continue
        if payload.get("role") not in {"user", "developer", "system"}:
            continue
        content = [part.get("text", "") for part in payload.get("content", [])]
        runner_inputs.extend(content)
        kinds = payload.get("internal_chat_message_metadata_passthrough", {}).get("content_item_kinds", [])
        if "user.text" in kinds:
            require(len(content) == len(kinds), "Native user content kinds do not identify each input")
            business_turns.extend(text for kind, text in zip(kinds, content) if kind == "user.text")
    return business_turns, runner_inputs


def read_run(root, path, row, model, effort, *, generation, with_skill):
    role = "agent" if generation else "judge"
    run = path / role / "run"
    archives = list(path.rglob("rollout-*.jsonl"))
    require(len(archives) == 1 and run in archives[0].parents,
            f"Expected one native {role} rollout for {row['case_id']}/{row['configuration']}")
    archive = archives[0]
    data = read_events(archive)
    meta = [entry["payload"] for entry in data if entry["type"] == "session_meta"]
    require(len(meta) == 1, f"Missing or repeated session header: {archive}")
    session = meta[0]["id"]
    require(meta[0]["model_provider"] == "baseline-gateway" and meta[0]["source"] == "exec"
            and meta[0]["session_id"] == session,
            f"Unexpected native session provenance: {archive}")
    require(isinstance(session, str) and re.fullmatch(r"[a-f0-9-]{36}", session)
            and archive.stem.endswith(session), f"Invalid native session ID: {archive}")
    contexts = [entry["payload"] for entry in data if entry["type"] == "turn_context"]
    require(contexts and all((item["model"], item["effort"]) == (model, effort) for item in contexts),
            f"Native turn has wrong model or effort: {archive}")
    usage = [entry["payload"] for entry in data if entry["type"] == "token_usage_record"]
    require(usage and all(item["session_id"] == item["thread_id"] == session for item in usage),
            f"Missing or unexpected native request session: {archive}")
    require(len({item["response_id"] for item in usage}) == len(usage),
            f"Duplicate native model response: {archive}")

    business_turns, inputs = prompt_content(data)
    raw_inputs = "\n".join([meta[0].get("base_instructions", {}).get("text", ""), *inputs])
    require("SKILL_UP_VARIANT" not in raw_inputs, f"Arm variable leaked into model input: {archive}")
    catalogs = re.findall(r"<skills_instructions>(.*?)</skills_instructions>", raw_inputs, flags=re.S)
    names = {name for catalog in catalogs for name in re.findall(r"(?m)^- ([\w-]+): ", catalog)}
    require(names == ({"goal-prompt"} if with_skill else set()) and (with_skill or not catalogs),
            f"Unexpected Skill catalog in {role} input: {archive}")
    require(with_skill or "<skill>" not in raw_inputs, f"Skill instructions leaked into {role}: {archive}")

    response = (run / "last-message.txt").read_text().strip()
    require(response, f"Native {role} returned no final response: {archive}")
    stdout = read_events(run / "stdout.json")
    starts = [event["thread_id"] for event in stdout if event["type"] == "thread.started"]
    messages = [event["item"]["text"] for event in stdout
                if event["type"] == "item.completed" and event["item"]["type"] == "agent_message"]
    require(starts == [session] and any(event["type"] == "turn.completed" for event in stdout)
            and messages and messages[-1].strip() == response
            and not any(event["type"] == "turn.failed" for event in stdout),
            f"Native {role} stdout did not finish in the archived session: {archive}")
    if generation:
        require(row["response"].strip() == response == (path / "response.md").read_text().strip(),
                f"Native result response and stored output differ: {archive}")
        require(business_turns and business_turns[0].strip() == row["prompt"].strip(),
                f"Native runner did not receive the reported prompt: {archive}")
    else:
        require(business_turns, f"Judge has no native task prompt: {archive}")

    return sha256(session.encode()), {
        "case_id": row["case_id"],
        "configuration": row["configuration"],
        "native_status": row["status"],
        "rollout": archive.relative_to(root).as_posix(),
        "rollout_sha256": sha256(archive.read_bytes()),
        "response_sha256": sha256(response.encode()),
        "native_requests": len(usage),
        "user_turns_sha256": [sha256(turn.strip().encode()) for turn in business_turns],
        "target_skill_available": with_skill,
    }


def audit_requests(root, sessions, model, effort):
    path = root / "broker-events.jsonl"
    data = read_events(path)
    pending = Counter()
    counts = Counter()
    sources = {}
    for event in data:
        kind = event.get("event")
        require(kind in {"accepted", "completed"}, f"Broker recorded an unsuccessful outcome: {kind}")
        session = event["session_sha256"]
        request = event["request_sha256"]
        require(session in sessions and event["thread_sha256"] == session and is_digest(request),
                "Broker request is not bound to a root archived session")
        require((event["model"], event["effort"]) == (model, effort),
                "Broker request used an unexpected model or effort")
        source = event["source_ip"]
        require(sources.setdefault(session, source) == source, "Model session used multiple network sources")
        identity = session, request
        if kind == "accepted":
            pending[identity] += 1
            counts[session] += 1
            totals = event["counts"]
            require(totals["allowed"] == totals["upstream_requests"] == counts.total()
                    and totals["denied"] == 0, "Broker request counters are incomplete")
        else:
            require(event["status"] == 200 and pending[identity] > 0,
                    "Broker completion is missing a matching accepted request")
            pending[identity] -= 1

    require(not any(pending.values()) and counts == {
        session: row["native_requests"] for session, row in sessions.items()
    }, "Broker requests and native usage records do not reconcile")
    return sources, sha256(path.read_bytes())


def audit_containers(root, sessions, sources, model, effort, *, generation):
    spec = read_json(root / "isolation.json")
    require((spec["model"], spec["effort"]) == (model, effort), "Docker policy pinned a different model or effort")
    role = "agent" if generation else "judge"
    lifecycle = {}
    for event in read_events(root / "docker-events.jsonl"):
        identity = event["container"]
        require(is_digest(identity), "Invalid Docker container ID")
        lifecycle.setdefault(identity, []).append(event)

    linked = set()
    for identity, events in lifecycle.items():
        audit_path = root / "container-audits" / f"{identity}.json"
        audit = read_json(audit_path)
        require(audit["image"] == spec["image_id"] and audit["readonly"] is True
                and audit["cap_drop"] == ["ALL"] and audit["networks"] == [spec["network"]]
                and not audit["bind_mounts"] and any("no-new-privileges" in value for value in audit["security_opt"])
                and audit["catalog_empty"] is True and audit["host_paths_hidden"] is True
                and audit["network_locked"] is True and audit["model_called_by_preflight"] is False
                and audit["variant_env_hidden"] is True
                and "ro" in audit["tmpfs"]["/root/.codex/skills"].split(","),
                f"Docker preflight did not prove isolation for {identity}")
        names = [event["event"] for event in events]
        require(names[:2] == ["created", "guard_passed"] and events[0]["image"] == spec["image_id"],
                f"Missing fresh Docker container lifecycle: {identity}")

        executions = [event for event in events if event["event"] == "codex_returned"]
        require(executions and all(event["role"] == role and event["returncode"] == 0 for event in executions),
                f"Unexpected Codex execution in Docker container {identity}")
        rendered = set()
        for event in executions:
            require(event["sessions"], f"Missing execution session in Docker container {identity}")
            for item in event["sessions"]:
                session = item["session_sha256"]
                require(item["thread_sha256"] == session, f"Unexpected Docker subthread: {identity}")
                rendered.add(session)
        require(len(rendered) == 1 and all(len(event["sessions"]) == 1 for event in executions),
                f"Expected one fresh model session in {identity}")
        session = rendered.pop()
        require(session in sessions and session not in linked and sources[session] == audit["source_ip"],
                f"Archived native session and guarded Docker container do not match: {identity}")
        linked.add(session)
        with_skill = sessions[session]["target_skill_available"]
        require(all(event["skill_available"] is with_skill for event in executions),
                f"Skill presence changed during evaluation: {identity}")
        expected_variants = {sessions[session]["configuration"]}
        if not generation:
            expected_variants.add(None)
        require(events[0]["variant"] in expected_variants, f"Recorded native arm differs from the archive: {identity}")

        receipt = root / "skill-install-audits" / f"{identity}.json"
        if with_skill:
            require(names.count("skill_installed") == 1 and names.index("skill_installed") < names.index("codex_returned"),
                    f"Treatment Skill not installed before execution: {identity}")
            skill = read_json(receipt)
            require(skill["container"] == identity and skill["files"] == spec["target_skill"]["files"]
                    and skill["catalog_names"] == ["goal-prompt"] and skill["model_called"] is False
                    and is_digest(skill["catalog_sha256"]), f"Treatment Skill hashes do not match snapshot: {identity}")
            sessions[session]["skill_install_audit_sha256"] = sha256(receipt.read_bytes())
        else:
            require("skill_installed" not in names and not receipt.exists(),
                    f"Target Skill installed in baseline or Judge: {identity}")
        sessions[session]["container"] = identity
        sessions[session]["container_audit_sha256"] = sha256(audit_path.read_bytes())

    require(linked == set(sessions), "Not all native sessions were linked to fresh guarded Docker containers")
    return list(lifecycle)


def audit_phase(root: Path, rows: list[dict], model: str, effort: str, *,
                generation: bool, expected_turns: list[str] | None = None) -> dict:
    """Reject incomplete or contaminated evidence before accepting a phase verdict."""
    outputs = output_rows(root, rows)
    configurations = {configuration for _, configuration in outputs}
    if generation:
        require(configurations == {"with_skill", "without_skill"}, "Generation requires both benchmark arms")
    else:
        require(configurations == {"with_skill"}, "Blind Judge requires a single native configuration per anonymous case")
    sessions = {}
    prompts = {}
    for (case, configuration), (path, row) in outputs.items():
        session, details = read_run(root, path, row, model, effort, generation=generation,
                                    with_skill=generation and configuration == "with_skill")
        require(session not in sessions, f"Native session reused in {case}/{configuration}")
        sessions[session] = details
        prompts.setdefault(case, {})[configuration] = details["user_turns_sha256"]
    if generation:
        require(all(set(pair) == configurations and pair["with_skill"] == pair["without_skill"]
                    for pair in prompts.values()), "Generation arms did not receive identical user turns")
        if expected_turns is not None:
            frozen_turns = [sha256(turn.strip().encode()) for turn in expected_turns]
            require(all(pair["with_skill"] == frozen_turns for pair in prompts.values()),
                    "Native user turns differ from the frozen case input")
    sources, broker_digest = audit_requests(root, sessions, model, effort)
    containers = audit_containers(root, sessions, sources, model, effort, generation=generation)
    return {
        "valid": True,
        "model": model,
        "effort": effort,
        "sessions": sessions,
        "containers": containers,
        "broker_events_sha256": broker_digest,
        "docker_events_sha256": sha256((root / "docker-events.jsonl").read_bytes()),
        "isolation_policy_sha256": sha256((root / "isolation.json").read_bytes()),
    }
