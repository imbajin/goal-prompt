#!/usr/bin/env python3
"""Exercise rejection of contaminated or incomplete strict A/B evidence."""

import json
import tempfile
import unittest
from pathlib import Path

from paired_audit import audit_phase, sha256


MODEL = "gpt-6.2-sol"
EFFORT = "medium"
SKILL = {"SKILL.md": "a" * 64}
HOST = "192.168.125.3"


def write(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(records, list):
        path.write_text("".join(json.dumps(record) + "\n" for record in records))
    else:
        path.write_text(json.dumps(records))


def native_record(kind, **payload):
    return {"type": kind, "payload": payload}


def fixture(root, *, generation=True, issue=None):
    image = "sha256:" + "a" * 64
    network = "goal-prompt-ab-" + "b" * 24
    write(root / "isolation.json", {
        "image_id": image, "network": network, "model": MODEL, "effort": EFFORT,
        **({"target_skill": {"files": SKILL}} if generation else {}),
    })
    role = "agent" if generation else "judge"
    arms = ("with_skill", "without_skill") if generation else ("with_skill", "with_skill")
    rows = []
    docker_events, broker_events = [], []
    for index, arm in enumerate(arms, 1):
        case = "test-case" if generation else f"candidate-{index}"
        outputs = root / "reports/iteration-1" / case / arm / "outputs"
        run = outputs / role / "run"
        identity = str(index) * 64
        session = f"1{index:07}-1234-789a-bcde-0123456789ab"
        session_hash = sha256(session.encode())
        with_skill = generation and index == 1
        response = "A candidate or verdict"
        prompt = "The frozen task"
        if index == 2 and issue == "prompt":
            prompt = "The modified task"
        if index == 2 and issue == "env":
            prompt = "SKILL_UP_VARIANT=without_skill"
        rows.append({"case_id": case, "configuration": arm, "status": "FAIL" if index == 2 else "PASS",
                     "response": response, "prompt": prompt})
        contents = [native_record("session_meta", id=session, session_id=session,
                                  model_provider="baseline-gateway", source="exec")]
        if with_skill:
            text = "<skills_instructions>\n- goal-prompt: About goals\n</skills_instructions>"
            contents.append(native_record("response_item", type="message", role="developer", content=[{"text": text}]))
        contents.extend([
            native_record("response_item", type="message", role="user", content=[{"text": prompt}],
                          internal_chat_message_metadata_passthrough={"content_item_kinds": ["user.text"]}),
            native_record("turn_context", model=MODEL, effort=EFFORT),
            native_record("token_usage_record", session_id=session, thread_id=session, response_id=f"resp-{index}"),
        ])
        write(run / f"rollout-2026-12-01-{session}.jsonl", contents)
        write(run / "stdout.json", [
            {"type": "thread.started", "thread_id": session},
            {"type": "item.completed", "item": {"type": "agent_message", "text": response}},
            {"type": "turn.completed"},
        ])
        (run / "last-message.txt").write_text(response)
        if generation:
            (outputs / "response.md").write_text(response + "\n")
        write(root / "container-audits" / f"{identity}.json", {
            "image": image, "readonly": True, "cap_drop": ["ALL"], "networks": [network],
            "bind_mounts": [], "security_opt": ["no-new-privileges"],
            "catalog_empty": True, "host_paths_hidden": True, "network_locked": True,
            "model_called_by_preflight": False, "variant_env_hidden": True, "source_ip": HOST,
            "tmpfs": {"/root/.codex/skills": "ro,nosuid"},
        })
        docker_events.extend([
            {"event": "created", "container": identity, "image": image, "variant": arm},
            {"event": "guard_passed", "container": identity},
        ])
        if with_skill:
            write(root / "skill-install-audits" / f"{identity}.json", {
                "container": identity, "files": SKILL, "catalog_names": ["goal-prompt"],
                "model_called": False, "catalog_sha256": "f" * 64,
            })
            docker_events.append({"event": "skill_installed", "container": identity})
        docker_events.append({
            "event": "codex_returned", "container": identity, "role": role, "returncode": 0,
            "skill_available": with_skill or (index == 2 and issue == "skill-leak"),
            "sessions": [{"session_sha256": session_hash, "thread_sha256": session_hash}],
        })
        request = {
            "model": MODEL, "effort": "high" if issue == "effort" and index == 2 else EFFORT,
            "session_sha256": session_hash, "thread_sha256": session_hash,
            "source_ip": "192.168.125.4" if issue == "ip" and index == 2 else HOST,
            "request_sha256": identity, "counts": {"allowed": index, "upstream_requests": index, "denied": 0},
        }
        broker_events.append({"event": "accepted", **request})
        if issue != "missing-completion" or index == 1:
            broker_events.append({"event": "completed", "status": 200, **request})
    write(root / "docker-events.jsonl", docker_events)
    write(root / "broker-events.jsonl", broker_events)
    return rows


class PairedAuditTest(unittest.TestCase):
    def audit(self, *, generation=True, issue=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = fixture(root, generation=generation, issue=issue)
            return audit_phase(root, rows, MODEL, EFFORT, generation=generation)

    def test_complete_generation_and_blind_judge(self):
        for generation in (True, False):
            with self.subTest(generation=generation):
                result = self.audit(generation=generation)
                self.assertTrue(result["valid"])
                self.assertEqual(len(result["sessions"]), 2)
                self.assertEqual(len(result["containers"]), 2)

    def test_contaminated_incomplete_and_replayed_evidence(self):
        for issue, generation, message in (
            ("prompt", True, "identical user turns"),
            ("env", True, "Arm variable leaked"),
            ("effort", True, "unexpected model or effort"),
            ("missing-completion", True, "do not reconcile"),
            ("ip", True, "guarded Docker container do not match"),
            ("skill-leak", False, "Skill presence changed"),
        ):
            with self.subTest(issue=issue):
                with self.assertRaisesRegex(RuntimeError, message):
                    self.audit(generation=generation, issue=issue)

    def test_rejects_error_rows_and_unknown_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = fixture(root)
            rows[0]["status"] = "ERROR"
            with self.assertRaisesRegex(RuntimeError, "Native run did not finish"):
                audit_phase(root, rows, MODEL, EFFORT, generation=True)
            rows[0]["status"] = "PASS"
            write(root / "reports/iteration-1/other-case/with_skill/outputs/judge/run/rollout-replay.jsonl", [])
            with self.assertRaisesRegex(RuntimeError, "output directories differ"):
                audit_phase(root, rows, MODEL, EFFORT, generation=True)

    def test_compares_actual_user_turns_to_case_instead_of_report_turn_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = fixture(root)
            for row in rows:
                row["turns"] = 3
            self.assertTrue(audit_phase(root, rows, MODEL, EFFORT, generation=True,
                                        expected_turns=["The frozen task\n"])["valid"])
            with self.assertRaisesRegex(RuntimeError, "differ from the frozen"):
                audit_phase(root, rows, MODEL, EFFORT, generation=True,
                            expected_turns=["The frozen task", "A required follow-up"])


if __name__ == "__main__":
    unittest.main()
