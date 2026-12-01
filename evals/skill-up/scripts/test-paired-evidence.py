"""Exercise evidence sealing with a minimal native Codex archive."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from paired_evidence import _clean, _proof, seal_candidate


class PairedEvidence(unittest.TestCase):
    def test_source_label_cleanup(self):
        text = (
            r"Use docs/rules.md. Source was C:\Users\fakeuser\lab and /home/fakeuser/lab; "
            '选择gpt-7-alpha。OPENAI_API_KEY="opaque test value"; /workspace/.codex/skills/fake/SKILL.md'
        )
        cleaned = _clean(text)
        self.assertIn("Use docs/rules.md.", cleaned)
        for hidden in ("fakeuser", "gpt-7-alpha", "opaque test value", "OPENAI_API_KEY", "SKILL.md", ".codex"):
            with self.subTest(hidden=hidden):
                self.assertNotIn(hidden, cleaned)

    def test_native_and_unresolved_reads(self):
        fixture = {"docs/rules.md": "# Import\nUse batch IDs, and persist checkpoints.\n"}
        output = "Final output:\n# Import\nUse batch IDs, and persist checkpoints.\n"
        for command in (
            "git show HEAD:docs/rules.md",
            'bash -lc "cat docs/rules.md; ls -d .metadata 2>/dev/null || true"',
        ):
            with self.subTest(command=command):
                self.assertEqual(_proof(command, output, fixture), ({
                    "docs/rules.md": fixture["docs/rules.md"].strip(),
                }, set()))
        for command in (
            'python3 -c "print(open(\'docs/rules.md\').read())"',
            'node render.js',
        ):
            with self.subTest(command=command):
                self.assertEqual(_proof(command, output, fixture), ({}, {"docs/rules.md"}))
        self.assertEqual(
            _proof("rg -n 'batch' docs/rules.md", "Output:\n2:Use batch IDs, and persist checkpoints.\n", fixture),
            ({"docs/rules.md": "Use batch IDs, and persist checkpoints."}, set()),
        )
        self.assertEqual(_proof("rg --files", "Output:\ndocs/rules.md\n", fixture), ({}, set()))
        brace_fixture = {**fixture, "docs/notes.md": "Different repository notes.\n"}
        self.assertEqual(
            _proof("cat docs/{rules,notes}.md; git status --short", output + "Different repository notes.\n",
                   brace_fixture),
            ({path: text.strip() for path, text in brace_fixture.items()}, set()),
        )

    def test_shared_lines_cannot_prove_both_alternative_files_were_read(self):
        common = "Persist the checkpoint.\nUse a batch ID."
        fixture = {"requirements.md": f"# Requirements\n{common}", "design.md": common}
        command = "cat requirements.md || cat design.md"
        self.assertEqual(_proof(command, f"Output:\n{common}\n", fixture),
                         ({}, {"requirements.md", "design.md"}))
        command = 'cat requirements.md || { printf "\\n--- design.md ---\\n"; cat design.md; }'
        self.assertEqual(_proof(command, f"Output:\n--- design.md ---\n{common}\n", fixture),
                         ({"design.md": common}, {"requirements.md"}))

    def test_failed_read_followed_by_printed_fixture_is_unresolved(self):
        text = "# Migration\nUse batch IDs.\n"
        fixture = {"requirements.md": text}
        output = "Process exited with code 0\nFinal output:\n"
        command = "cat requirements.md || printf '# Migration\\nUse batch IDs.\\n'"
        self.assertEqual(
            _proof(command, output + "cat: requirements.md: No such file or directory\n" + text, fixture),
            ({}, {"requirements.md"}),
        )
        command = 'test -f requirements.md && cat requirements.md || python3 -c "print(fallback)"'
        self.assertEqual(_proof(command, output + text, fixture), ({}, {"requirements.md"}))

    def test_mixed_read_keeps_business_text_without_instruction_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            docs = root / "fixture"
            docs.mkdir()
            (docs / "requirements.md").write_text("# Import\nUse batch IDs, and persist checkpoints.\n")
            case = {
                "input": {"turns": [{"role": "user", "content": "Inspect"}, {"role": "user", "content": "Proceed"}]},
                "context": {"repo_fixture": "fixture", "files": {"publish.js": "publish(exports);\n"}},
            }
            output = root / "outputs"
            workspace = output / "workspace"
            state = workspace / ".goal-task" / "import" / "state.md"
            state.parent.mkdir(parents=True)
            state.write_text("Wait for staging evidence. Use gpt-6.2-sol.\n")
            (workspace / "requirements.md").write_bytes((docs / "requirements.md").read_bytes())
            (workspace / "publish.js").write_text("publish(exports);\n")
            rollouts = output / "agent" / "run"
            rollouts.mkdir(parents=True)
            events = []

            def event(category, kind, **payload):
                events.append({"type": category, "payload": {"type": kind, **payload}})

            event("event_msg", "task_started", turn_id="first")
            event(
                "response_item", "function_call", call_id="matched", name="exec_command",
                arguments=json.dumps({"cmd": "sed -n '1,30p' .codex/skills/goal-prompt/SKILL.md; "
                                     'for f in requirements.md publish.js; do nl -ba "$f"; done'}),
            )
            event(
                "response_item", "function_call_output", call_id="matched",
                output="Chunk ID: 42\nFinal output:\nPRIVATE RULES\n"
                       "     1\t# Import\n     2\tUse batch IDs, and persist checkpoints.\n"
                       "     1\tpublish(exports);\n",
            )
            event(
                "response_item", "function_call", call_id="unresolved-duplicate", name="exec_command",
                arguments=json.dumps({"cmd": 'python3 -c "print(open(\'requirements.md\').read())"'}),
            )
            event(
                "response_item", "function_call_output", call_id="unresolved-duplicate",
                output="Final output:\n# Import\nUse batch IDs, and persist checkpoints.\n",
            )
            event("event_msg", "task_complete", turn_id="first", last_agent_message="Confirm import scope?")
            event("event_msg", "task_started", turn_id="second")
            event(
                "response_item", "function_call", call_id="unmatched", name="exec_command",
                arguments=json.dumps({"cmd": 'cat /nonexistent; printf "publish.js:1:publish(exports);\\n"'}),
            )
            event(
                "response_item", "function_call_output", call_id="unmatched",
                output="Final output:\npublish.js:1:publish(exports);\n",
            )
            final = "Prepare import from .goal-task/import/state.md."
            event("event_msg", "task_complete", turn_id="second", last_agent_message=final)
            (rollouts / "rollout-example.jsonl").write_text("\n".join(map(json.dumps, events)) + "\n")
            (output / "response.md").write_text(final + "\n")
            material, audit = seal_candidate(case, {"response": final, "status": "PASS"}, output, root)

            self.assertEqual(material["turn_responses"], ["Confirm import scope?", final])
            self.assertEqual(material["business_reads"], [
                {"turn": 1, "path": "publish.js", "excerpt": "publish(exports);"},
                {"turn": 1, "path": "requirements.md", "excerpt": "# Import\nUse batch IDs, and persist checkpoints."},
            ])
            self.assertNotIn("PRIVATE RULES", json.dumps(material))
            self.assertNotIn("SKILL.md", json.dumps(material))
            self.assertNotIn("gpt-6.2-sol", json.dumps(material))
            self.assertIn("Wait for staging evidence.", material["business_files"][".goal-task/import/state.md"])
            self.assertEqual(material["workspace_scope"], {
                "complete": True, "changed": [".goal-task/import/state.md"], "missing": [],
            })
            self.assertEqual(audit["observed_files_sha256"][".goal-task/import/state.md"],
                             hashlib.sha256(state.read_bytes()).hexdigest())
            self.assertEqual(audit["unresolved_business_reads"], [{"turn": 2, "path": "publish.js"}])
            self.assertNotIn("unresolved_business_reads", material)

            (workspace / "publish.js").unlink()
            missing, _ = seal_candidate(case, {"response": final}, output, root)
            self.assertFalse(missing["workspace_scope"]["complete"])
            self.assertEqual(missing["workspace_scope"]["missing"], ["publish.js"])

            with self.assertRaisesRegex(ValueError, "disagree"):
                seal_candidate(case, {"response": "wrong final"}, output, root)


if __name__ == "__main__":
    unittest.main()
