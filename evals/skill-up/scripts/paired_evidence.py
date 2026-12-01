"""Seal native skill-up outputs before independent judging."""

import hashlib
import json
import re
import shlex
from difflib import SequenceMatcher
from pathlib import Path, PurePosixPath

from isolation_evidence import redact


PRIVATE_ROOTS = {".codex", ".git"}
PRIVATE_LABEL = re.compile(
    r"/(?:root|home|tmp|private/var|run/secrets|mnt)/[^\s`<>\"'，。；]+"
    r"|\b[A-Z]:[\\/]Users[\\/][^\s`<>\"'，。；]+"
    r"|(?<![A-Za-z0-9_])(?:OPENAI_(?:API_KEY|AUTH_TOKEN|ACCESS_TOKEN)|CODEX_HOME"
    r"|BASELINE_(?:API_BASE_URL|MODEL|EFFORT))(?![A-Za-z0-9_])"
    r"(?:[ \t]*[:=][ \t]*(?:\"[^\r\n\"]*\"|'[^\r\n']*'|[^\s,;]+))?"
    r"|(?<![A-Za-z0-9_])gpt[-_ ]?\d[A-Za-z0-9_.-]*(?![A-Za-z0-9_])"
    r"|\b(?:sk-[A-Za-z0-9_-]{16,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b"
    r"|(?<![\w.-])\.?/?\.codex/[^\s`<>\"'，。；]+",
    re.IGNORECASE,
)
FILE_READERS = {"cat", "sed", "nl", "head", "tail"}
SEARCH_READERS = {"rg", "grep"}
SHELLS = {"bash", "sh", "zsh"}
SCRIPT_EMITTER = re.compile(r"(?:python|node|ruby|perl|awk)[0-9.]*")
PRINTED_HEADING = re.compile(r"(?:\\n)*--- (?:%s|[A-Za-z0-9_./ -]+) ---(?:\\n)*")
METADATA_COMMANDS = {"pwd", "ls", "sort", "find", "git", "command", "type", "true", "false", "test", "[", "cd", "set"}
OUTPUT_HEADER = re.compile(r"(?m)^(?:Final output|Output):\n")
LINE_NUMBER = re.compile(r"(?m)^[ \t]*\d+\t")
FILE_HEADING = re.compile(r"(?m)^--- (?P<path>[^\n]+?) ---$")
BRACE_FILES = re.compile(r"([^{}]*)\{([A-Za-z0-9_.-]+(?:,[A-Za-z0-9_.-]+)+)\}([^{}]*)")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _clean(text: str) -> str:
    return PRIVATE_LABEL.sub("[运行来源已隐藏]", redact(text)[0])


def _public_path(value: str) -> str:
    path = PurePosixPath(value)
    if (not path.parts or path.is_absolute() or ".." in path.parts or "\\" in value
            or any(char in value for char in "\x00\r\n")
            or path.parts[0] in PRIVATE_ROOTS):
        raise ValueError("Invalid or private business evidence path")
    return path.as_posix()


def _archive_files(root: Path, *, fixture: bool = False) -> dict[str, bytes]:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Missing or unsafe workspace archive")
    files = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if PurePosixPath(name).parts[0] in PRIVATE_ROOTS:
            if fixture:
                raise ValueError("Business fixture includes framework metadata")
            continue
        _public_path(name)
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("Non-regular business evidence path")
        if path.is_file():
            files[name] = path.read_bytes()
    return files


def _baseline(case: dict, fixture_base: Path) -> dict[str, bytes]:
    context = case.get("context") or {}
    baseline = {}
    if fixture := context.get("repo_fixture"):
        root = fixture_base.resolve(strict=True)
        requested = root / _public_path(fixture)
        source = requested.resolve(strict=True)
        if source != requested or not source.is_relative_to(root):
            raise ValueError("Unsafe repo_fixture")
        baseline = _archive_files(source, fixture=True)
    for path, content in (context.get("files") or {}).items():
        baseline[_public_path(path)] = content.encode()
    return baseline


def _full_excerpt(source: str, output: str) -> str:
    source = source.strip()
    return source if source and f"\n{source}\n" in f"\n{output}\n" else ""


def _match_excerpt(source: str, output: str) -> str:
    """Return only known fixture lines, including partial line-numbered reads."""
    if whole := _full_excerpt(source, output):
        return whole
    source = source.strip()
    lines = source.splitlines()
    matcher = SequenceMatcher(None, lines, output.splitlines(), autojunk=False)
    start, _, size = matcher.find_longest_match()
    selected = lines[start:start + size]
    if sum(bool(line.strip()) for line in selected) >= 2:
        return "\n".join(selected).strip("\n")
    return ""


def _file_arguments(arguments: set[str]) -> set[str]:
    paths = set()
    for argument in arguments:
        if choices := BRACE_FILES.fullmatch(argument):
            prefix, names, suffix = choices.groups()
            paths.update(prefix + name + suffix for name in names.split(","))
        else:
            paths.add(argument)
    return {path.removeprefix("/workspace/").removeprefix("./") for path in paths}


def _read_targets(command: str, *, depth: int = 0) -> tuple[set[str], set[str], bool, bool]:
    """Recognize direct file arguments and fixed-list shell read loops."""
    lexer = shlex.shlex(command.replace("\n", ";"), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return set(), set(), False, True
    paths, search_paths, loop_variables = set(), set(), {}
    search_read = unknown_output = False
    start = 0
    for end, token in enumerate([*tokens, ";"]):
        if not token or not all(char in ";&|" for char in token):
            continue
        segment = tokens[start:end]
        start = end + 1
        if segment and segment[0] in {"{", "do", "then", "else"}:
            segment = segment[1:]
        if not segment:
            continue
        name, *args = segment
        name = PurePosixPath(name).name
        redirects = (
            arg for index, arg in enumerate(args)
            if arg in {">", ">>", "<<"}
            and not (arg == ">" and index > 0 and args[index - 1:index + 2] == ["2", ">", "/dev/null"])
        )
        if name in {"apply_patch", "tee"} or any(redirects):
            return set(), set(), False, True
        if name == "printf":
            unknown_output |= not args or not PRINTED_HEADING.fullmatch(args[0])
        elif name == "echo" or (SCRIPT_EMITTER.fullmatch(name) and args != ["--version"]):
            unknown_output = True
        elif (name not in FILE_READERS | SEARCH_READERS | SHELLS | METADATA_COMMANDS
              and name not in {"for", "done", "fi", "if", "}"}
              and args != ["--version"]):
            unknown_output = True
        if name == "for" and len(args) >= 3 and args[1] == "in":
            loop_variables[args[0]] = args[2:]
        if name in SHELLS and depth < 2 and len(args) == 2 and args[0] in {"-c", "-lc", "-cl"}:
            nested_paths, nested_search_paths, nested_search, nested_unknown = _read_targets(args[1], depth=depth + 1)
            paths.update(nested_paths)
            search_paths.update(nested_search_paths)
            search_read |= nested_search
            unknown_output |= nested_unknown
        elif name in SHELLS:
            unknown_output = True
        if name == "git" and args and args[0] == "show":
            file_refs = []
            for arg in args[1:]:
                ref, separator, path = arg.partition(":")
                if separator and re.fullmatch(r"[A-Za-z0-9_.~^/@-]*", ref):
                    file_refs.append(path)
            paths.update(file_refs)
            unknown_output |= not file_refs
        elif name == "git":
            unknown_output |= not args or (
                args[0] not in {"status", "remote", "rev-parse", "diff"} and args != ["log", "-1", "--oneline"]
            )
        if name in FILE_READERS or (name in SEARCH_READERS and "--files" not in args):
            if name == "sed" and (
                len(args) < 3 or args[0] != "-n" or not re.fullmatch(r"\d+(?:,\d+)?p(?:;\d+(?:,\d+)?p)*", args[1])
            ):
                unknown_output = True
            if name == "rg" and any(arg.startswith(("-r", "--replace")) for arg in args):
                unknown_output = True
            arguments = set()
            for arg in args:
                if arg.startswith("$"):
                    arguments.update(loop_variables.get(arg[1:].strip("{}"), []))
                else:
                    arguments.add(arg)
            paths.update(arguments)
            if name in SEARCH_READERS:
                search_paths.update(arguments)
                search_read = True
    return (
        _file_arguments(paths),
        _file_arguments(search_paths),
        search_read,
        unknown_output,
    )


def _search_excerpt(path: str, source: str, output: str, *, use_local_lines: bool = False) -> str:
    source_lines = source.splitlines()
    matches = []
    prefix = r"(?:\./|/workspace/)?" + re.escape(path) + ":"
    pattern = r"(?:" + prefix + ")?" if use_local_lines else prefix
    for entry in re.finditer(r"(?m)^" + pattern + r"(?:(\d+):)?([^\n]+)$", output):
        number, line = entry.groups()
        if ((number and 0 < int(number) <= len(source_lines) and source_lines[int(number) - 1] == line)
                or (not number and line in source_lines)):
            matches.append(line)
    return "\n".join(dict.fromkeys(matches))


def _proof(command: str, raw_output: str, fixtures: dict[str, str]) -> tuple[dict[str, str], set[str]]:
    # Never send arguments or output to the Judge. A mixed read can contain
    # repository text, skill instructions, CLI metadata, and environment data.
    targets, search_targets, search_read, unknown_output = _read_targets(command)
    header = OUTPUT_HEADER.search(raw_output)
    if not header:
        return {}, set()
    output = LINE_NUMBER.sub("", raw_output[header.end():].replace("\r\n", "\n"))
    named_paths = targets & fixtures.keys()
    named_search_paths = search_targets & fixtures.keys()
    markers = list(FILE_HEADING.finditer(output))
    marked_scopes = {
        marker["path"].removeprefix("/workspace/").removeprefix("./"):
            output[marker.end():markers[index + 1].start() if index + 1 < len(markers) else len(output)]
        for index, marker in enumerate(markers)
    }
    unmarked_output = FILE_HEADING.sub("", output)
    output_lines = set(unmarked_output.splitlines())
    evidence, unresolved = {}, set()
    for path, contents in fixtures.items():
        # Repo-wide search can prove a read without an explicit path argument.
        standalone = named_search_paths == named_paths == {path}
        labelled = _search_excerpt(path, contents, output, use_local_lines=standalone)
        path_pattern = r"(?:\./|/workspace/)?" + re.escape(path)
        failed_read = re.search(
            r"(?m)^(?:cat|sed|nl|head|tail|rg|grep):[^\n]*?(?<![\w./-])" + path_pattern + r"(?![\w./-])",
            output,
        )
        excerpt = _match_excerpt(contents, marked_scopes.get(path, unmarked_output)) if path in targets else ""
        shared = False
        if excerpt:
            # A shared excerpt could have come from a different target, such
            # as an alternative shell branch. Require a per-file boundary or
            # enough distinct output to tie it to this fixture.
            shared = path not in marked_scopes and any(
                _full_excerpt(excerpt, fixtures[other]) for other in named_paths - {path}
            )
            if not shared and not unknown_output and not failed_read:
                evidence[path] = excerpt
                continue
        if search_read and labelled and not unknown_output and not failed_read:
            evidence[path] = labelled
            continue
        if shared or ((unknown_output or failed_read) and (excerpt or labelled)):
            unresolved.add(path)
            continue
        mentioned = re.search(r"(?<![\w./-])" + path_pattern + r"(?![\w./-])", command)
        whole_file = _full_excerpt(contents, unmarked_output)
        single_lines = {line for line in contents.splitlines() if len(line.strip()) >= 20}
        if ((mentioned and (labelled or whole_file or single_lines & output_lines))
                or len(whole_file) >= 20):
            # A matching excerpt with unclear provenance cannot be passed as
            # proof or silently scored as a file the assistant never read.
            unresolved.add(path)
    return evidence, unresolved


def _rollout(archive: Path, fixtures: dict[str, str]) -> tuple[list[str], list[dict], list[dict], str]:
    logs = sorted(archive.glob("rollout-*.jsonl"))
    if len(logs) != 1 or logs[0].is_symlink() or not logs[0].is_file():
        raise ValueError("Expected one native Codex rollout")
    raw_log = logs[0].read_bytes()
    turns, evidence, unresolved = [], {}, set()
    active_turn = None
    commands = {}
    for line in raw_log.splitlines():
        entry = json.loads(line)
        payload = entry["payload"]
        kind = payload.get("type")
        if entry["type"] == "event_msg":
            if kind == "task_started":
                if active_turn is not None or not payload.get("turn_id"):
                    raise ValueError("Invalid native rollout turn start")
                active_turn = payload["turn_id"]
            elif kind == "task_complete":
                last = payload.get("last_agent_message")
                if not active_turn or active_turn != payload.get("turn_id") or not isinstance(last, str) or not last.strip():
                    raise ValueError("Missing native rollout turn response")
                turns.append(last)
                active_turn = None
        elif entry["type"] == "response_item" and active_turn is not None:
            if kind == "function_call" and payload.get("name") in {"exec_command", "shell_command", "shell", "write_stdin"}:
                arguments = json.loads(payload["arguments"])
                command = arguments.get("cmd") or arguments.get("command")
                if payload["name"] == "write_stdin":
                    command = ""
                if isinstance(command, str):
                    commands[payload["call_id"]] = command
            elif kind == "function_call_output" and payload.get("call_id") in commands:
                command = commands.pop(payload["call_id"])
                tool_output = payload.get("output")
                if isinstance(tool_output, str):
                    turn = len(turns) + 1
                    excerpts_by_path, uncertain = _proof(command, tool_output, fixtures)
                    unresolved.update((turn, path) for path in uncertain)
                    for path, excerpt in excerpts_by_path.items():
                        key = turn, path
                        excerpts = evidence.setdefault(key, [])
                        if not any(excerpt in current for current in excerpts):
                            excerpts[:] = [current for current in excerpts if current not in excerpt]
                            excerpts.append(excerpt)
    if active_turn is not None or commands:
        raise ValueError("Native rollout terminated before evidence was complete")
    reads = [
        {"turn": turn, "path": _clean(path), "excerpt": _clean("\n[…]\n".join(excerpts))}
        for (turn, path), excerpts in sorted(evidence.items())
    ]
    unresolved_reads = [
        {"turn": turn, "path": path}
        for turn, path in sorted(unresolved - evidence.keys())
    ]
    return turns, reads, unresolved_reads, _digest(raw_log)


def seal_candidate(case: dict, row: dict, outputs: Path, fixture_base: Path) -> tuple[dict, dict]:
    """Return blind material and a separate host-only evidence receipt."""
    baseline = _baseline(case, fixture_base)
    fixtures = {
        path: text for path, data in baseline.items()
        if (text := data.decode("utf-8", errors="replace")).encode() == data
    }
    turns, reads, unresolved_reads, rollout_hash = _rollout(outputs / "agent" / "run", fixtures)
    expected_turns = len(case["input"].get("turns") or [case["input"]["prompt"]])
    response_path = outputs / "response.md"
    final = row.get("response")
    if (len(turns) != expected_turns or not isinstance(final, str)
            or turns[-1].strip() != final.strip()
            or response_path.is_symlink() or response_path.read_text().strip() != final.strip()):
        raise ValueError("Native result, archived response, and rollout disagree")
    workspace_path = outputs / "workspace"
    # The native collector does not create this directory if nothing matched.
    observed = _archive_files(workspace_path) if workspace_path.exists() or workspace_path.is_symlink() else {}
    missing = sorted(set(baseline) - observed.keys())
    changed = sorted(path for path, data in observed.items() if baseline.get(path) != data)
    state = {
        _clean(path): _clean(data.decode())
        for path, data in observed.items() if path.startswith(".goal-task/")
    }
    # Missing fixtures may mean deletion or a collection failure. Either way,
    # there is insufficient evidence to claim the business tree stayed intact.
    scope = {
        "complete": not missing,
        "changed": list(map(_clean, changed)),
        "missing": list(map(_clean, missing)),
    }
    material = {
        "final": _clean(final),
        "turn_responses": list(map(_clean, turns)),
        "business_reads": reads,
        "business_files": state,
        "workspace_scope": scope,
    }
    audit = {
        "rollout_sha256": rollout_hash,
        "response_sha256": _digest(response_path.read_bytes()),
        "baseline_files_sha256": {path: _digest(data) for path, data in baseline.items()},
        "observed_files_sha256": {path: _digest(data) for path, data in observed.items()},
        "unresolved_business_reads": unresolved_reads,
        "changed_paths": changed,
        "missing_paths": missing,
        "native_status": row.get("status"),
        "workspace_scope_complete": scope["complete"],
    }
    return material, audit
