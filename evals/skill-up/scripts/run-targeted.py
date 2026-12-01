#!/usr/bin/env python3
"""冻结并运行仅 with-Skill 的定向评测；不复制凭据或改写 HOME/CODEX_HOME。"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

INVOCATION_PREFIX = (
    "$goal-prompt\n"
    "请先读取当前工作区的 .codex/skills/goal-prompt/SKILL.md，再按其适用边界处理下方原始请求。"
    "如果原始请求明确是普通非目标工作，直接处理原任务，不生成目标文本。\n\n原始请求：\n"
)

DISABLED_FEATURES = (
    "apps", "plugins", "memories", "goals", "multi_agent", "multi_agent_v2",
    "skill_search", "hooks", "browser_use", "browser_use_external",
    "browser_use_full_cdp_access", "computer_use", "in_app_browser",
    "workspace_dependencies", "image_generation", "remote_plugin",
)
DEFAULT_EFFORT = "medium"
DEFAULT_JUDGE_EFFORT = "high"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def captured(command: list[str]) -> str:
    return subprocess.check_output(command, text=True, stderr=subprocess.STDOUT).strip()


def case_judge_plan(config: dict, case: dict, installed_codex_version: str | None = None) -> dict:
    """记录有效配置；不是已观察到的模型或运行版本。"""
    if "judges" in case:
        members, selection, multi = case["judges"], "case.judges", True
    elif "judge" in case:
        local = copy.deepcopy(case["judge"])
        if "judges" not in config:
            global_judge = config.get("judge", {})
            if not local.get("type"):
                local = copy.deepcopy(global_judge)
            else:
                if not local.get("model") and local.get("engine") is None:
                    local["model"] = global_judge.get("model")
                    if local["type"] == "agent_judge" and global_judge.get("engine") is not None:
                        local["engine"] = copy.deepcopy(global_judge["engine"])
                for field in ("pass_threshold", "timeout_seconds"):
                    if local.get(field) is None and field in global_judge:
                        local[field] = global_judge[field]
        members, selection, multi = [local], "case.judge", False
    elif "judges" in config:
        members, selection, multi = config["judges"], "eval.judges", True
    else:
        members, selection, multi = [config.get("judge", {})], "eval.judge", False
    if not isinstance(members, list) or not members:
        raise ValueError(f"case {case.get('id')} 的 judges 必须为非空列表")
    result = []
    for member in members:
        identity = {"id": member.get("id"), "type": member.get("type"), "engine": None}
        if member.get("type") == "agent_judge":
            explicit = member.get("engine") is not None
            engine = member["engine"] if explicit else config["engine"]
            model = copy.deepcopy(engine.get("model", {}))
            if not explicit and member.get("model"):
                provider, separator, name = member["model"].partition("/")
                model = {"provider": provider if separator else model.get("provider"),
                         "name": name if separator else provider}
            identity["engine"] = {"name": engine.get("name"), "version": engine.get("version"),
                                  "model": {"provider": model.get("provider"), "name": model.get("name")}}
            identity["engine_source"] = "judge.engine" if explicit else "runner_with_judge_model"
            identity["version_policy"] = ("explicit_pin" if engine.get("version") else "explicit_unversioned") if explicit else "runner_host_version"
            if (explicit and engine.get("name") == "codex" and engine.get("version") and installed_codex_version
                    and config.get("environment", {}).get("type", "none") == "none"):
                if str(engine["version"]) != installed_codex_version:
                    raise ValueError(f"case {case.get('id')} 的 Judge 固定 Codex {engine['version']}，"
                                     f"当前安装 {installed_codex_version}；请使用匹配版本，不能把配置版本当作实际版本")
                identity["version_policy"] = "explicit_pin_matches_host_preflight"
        elif member.get("script_path"):
            identity["script_path"] = member["script_path"]
        result.append(identity)
    return {"selection": selection, "multi": multi, "members": result,
            "evidence": "frozen_configuration_not_runtime_observation"}


def reject_skill_symlinks(skill: Path) -> None:
    """拒绝 Skill 树内所有符号链接，包括失效链接；不读取链接目标。"""
    if skill.is_symlink() or any(path.is_symlink() for path in skill.rglob("*")):
        raise ValueError("Skill 源码树不能包含符号链接；请提供独立的普通目录")


def file_inventory(root: Path) -> dict[str, str]:
    """Use the same file/hash inventory for source stability and frozen evidence."""
    reject_skill_symlinks(root)
    return {str(path.relative_to(root)): digest(path) for path in sorted(root.rglob("*")) if path.is_file()}


def copy_skill_tree(skill: Path, destination: Path) -> None:
    """复制前后检查，并保留复制中出现的链接以避免默认解引用。非 OS 隔离。"""
    reject_skill_symlinks(skill)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive ownership: never remove a pre-existing output on failure.
    destination.mkdir()
    try:
        shutil.copytree(skill, destination, symlinks=True, dirs_exist_ok=True)
        reject_skill_symlinks(skill)
        reject_skill_symlinks(destination)
    except BaseException:
        shutil.rmtree(destination)
        raise


def discover_host_skills() -> list[str]:
    roots = {Path.home() / ".codex/skills", Path.home() / ".agents/skills", Path("/etc/codex/skills")}
    if os.environ.get("CODEX_HOME"):
        roots.add(Path(os.environ["CODEX_HOME"]) / "skills")
    paths = set()
    for root in sorted(roots):
        visited = set()
        for current, dirs, files in os.walk(root, followlinks=True):
            resolved = Path(current).resolve()
            if resolved in visited:
                dirs[:] = []
                continue
            visited.add(resolved)
            if "SKILL.md" in files:
                paths.add(str((Path(current) / "SKILL.md").resolve()))
    return sorted(paths)


def make_wrapper(directory: Path, binary: str, host_paths: list[str], model: str,
                 effort: str, judge_efforts: dict[str, str]) -> dict:
    flags = ["--ignore-user-config", "--ignore-rules",
             "-c", "web_search=\"disabled\"", "--enable", "skip_host_skill_discovery"]
    for feature in DISABLED_FEATURES:
        flags.extend(("--disable", feature))
    disabled = ",".join("{path=" + json.dumps(path) + ",enabled=false}" for path in host_paths)
    flags.extend(("-c", "skills.config=[" + disabled + "]"))
    wrapper = directory / "codex"
    wrapper.write_text(
        "#!/usr/bin/env python3\nimport os, sys\n"
        f"binary = {binary!r}\nflags = {flags!r}\n"
        f"execution_model = {model!r}\nexecution_effort = {effort!r}\n"
        f"judge_efforts = {judge_efforts!r}\ndefault_judge_effort = {DEFAULT_JUDGE_EFFORT!r}\n"
        """args = sys.argv[1:]
if args and args[0] == "exec":
    # skill-up 0.16 always sends the configured model as -m, including resume.
    requested_model = next((value for flag, value in zip(args[:-2], args[1:-1]) if flag == "-m"), None)
    run_effort = execution_effort if requested_model == execution_model else judge_efforts.get(
        requested_model, default_judge_effort)
    args = ["exec", *flags, "-c", 'model_reasoning_effort="' + run_effort + '"', *args[1:]]
os.execv(binary, [binary, *args])
""")
    wrapper.chmod(0o755)
    return {"binary": binary, "exec_flags": flags, "sha256": digest(wrapper)}


def skills_catalog(text: str) -> tuple[list[str], list[str]]:
    names, roots = [], []
    for block in re.findall(r"<skills_instructions>(.*?)</skills_instructions>", text, re.DOTALL):
        names.extend(re.findall(r"^\s*- ([\w][\w:-]*): ", block, re.MULTILINE))
        roots.extend(re.findall(r"^\s*- `r\d+` = `([^`]+)`", block, re.MULTILINE))
    return sorted(set(names)), sorted(set(roots))


def prompt_catalog(artifact: Path) -> tuple[list[str], list[str]]:
    texts = []
    for item in json.loads(artifact.read_text()):
        for block in item.get("content", []):
            if isinstance(block, dict):
                texts.append(block.get("text", ""))
    return skills_catalog("\n".join(texts))


def verify_catalog_evidence(output: Path, manifest: dict) -> None:
    if "catalog_preflight" not in manifest:
        raise ValueError("旧冻结记录缺少 catalog 隔离证明；仅可归档，必须重新冻结后执行")
    catalog = manifest["catalog_preflight"]
    artifact = output / "catalog-prompt-input.json"
    if not artifact.is_file() or digest(artifact) != catalog.get("prompt_input_sha256"):
        raise ValueError("冻结 catalog 证据不存在或哈希不匹配")
    names, roots = prompt_catalog(artifact)
    expected_root = str((output / "catalog-probe/.codex/skills").resolve())
    actual_roots = [str(Path(root).resolve()) for root in roots]
    recorded_roots = [str(Path(root).resolve()) for root in catalog.get("skill_roots", [])]
    if (catalog.get("model_called") is not False or names != ["goal-prompt"]
            or catalog.get("available_skill_names") != names
            or actual_roots != [expected_root] or recorded_roots != actual_roots):
        raise ValueError("冻结 catalog 元数据与证据不符，或未隔离到 workspace target")


def catalog_preflight(output: Path, binary: str, flags: list[str], skill: Path) -> dict:
    workspace = output / "catalog-probe"
    copy_skill_tree(skill, workspace / ".codex/skills/goal-prompt")
    debug_flags = [flag for flag in flags if flag not in ("--ignore-user-config", "--ignore-rules")]
    command = [binary, *debug_flags, "debug", "prompt-input", "检查本地目标 Skill 元数据。"]
    result = subprocess.run(command, cwd=workspace, capture_output=True, text=True)
    artifact = output / "catalog-prompt-input.json"
    artifact.write_text(result.stdout)
    (output / "catalog-preflight.stderr.log").write_text(result.stderr)
    if result.returncode:
        raise ValueError("Codex catalog 静态预检失败；尚未派发模型")
    names, roots = prompt_catalog(artifact)
    expected = str((workspace / ".codex/skills").resolve())
    if names != ["goal-prompt"] or [str(Path(root).resolve()) for root in roots] != [expected]:
        raise ValueError(f"catalog 未隔离到 workspace target：names={names}, roots={roots}；尚未派发模型")
    return {"available_skill_names": names, "skill_roots": roots,
            "prompt_input_sha256": digest(artifact), "model_called": False}


def audit_outputs(output: Path) -> None:
    audits = []
    for transcript in sorted(output.rglob("stdout.json")):
        reads = []
        commands = []
        for line in transcript.read_text(errors="replace").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            item = event.get("item", {})
            if event.get("type") != "item.completed" or not item.get("command"):
                continue
            command = item["command"]
            commands.append(command)
            if ("SKILL.md" in command or "references/" in command) and item.get("exit_code") == 0:
                content = item.get("aggregated_output", "")
                reads.append({"command": command, "output_characters": len(content),
                              "output_utf8_bytes": len(content.encode()),
                              "output_sha256": hashlib.sha256(content.encode()).hexdigest()})
        host_reads = [c for c in commands if re.search(
            r"(?:/Users/[^/]+/\.(?:agents|codex)/skills|/Users/[^/]+/github/goal-prompt|/memories/)", c)]
        observed = []
        catalog_names, catalog_roots = set(), set()
        for rollout in transcript.parent.glob("rollout-*.jsonl"):
            for line in rollout.read_text(errors="replace").splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "response_item":
                    payload = event.get("payload", {})
                    if payload.get("role") == "developer":
                        text = "\n".join(block.get("text", "") for block in payload.get("content", []) if isinstance(block, dict))
                        names, roots = skills_catalog(text)
                        catalog_names.update(names)
                        catalog_roots.update(roots)
                if event.get("type") == "turn_context":
                    payload = event.get("payload", {})
                    value = {k: payload.get(k) for k in ("model", "effort", "cwd", "approval_policy", "sandbox_policy")}
                    if value not in observed:
                        observed.append(value)
        audits.append({
            "artifact": str(transcript.relative_to(output)), "successful_skill_read_commands": reads,
            "reference_names_mentioned_in_commands": sorted(set(re.findall(r"references/[\w./-]+", "\n".join(r["command"] for r in reads)))),
            "host_target_or_memory_read_candidates": host_reads, "observed_turn_context": observed,
            "available_skill_names": sorted(catalog_names), "catalog_skill_roots": sorted(catalog_roots),
            "note": "成功命令及输出长度仅为审计线索；需结合 transcript 确认实际读取。重复读取累计与初始 context 不同；非 OS 隔离证明。",
        })
    write_json(output / "transcript-audit.json", audits)


def frozen_environment(output: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = str(output / "bin") + os.pathsep + env["PATH"]
    # --config overlays user settings. Point the user layer to the same empty
    # file and run from the snapshot to exclude the caller's project layer.
    env["SKILL_UP_CONFIG"] = str(output / "snapshot/user-config.yaml")
    for key in ("CODEX_THREAD_ID", "CODEX_INTERNAL_ORIGINATOR_OVERRIDE", "CODEX_API_KEY",
                "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"):
        env.pop(key, None)
    return {key: value for key, value in env.items() if not key.startswith("OTEL_")}


def run_frozen(output: Path, skill_up: Path, manifest: dict) -> int:
    # Recheck prepared payloads before hashing: identical-byte and dangling
    # links are otherwise invisible to the file/hash map.
    reject_skill_symlinks(output / "snapshot")
    if manifest.get("validated") is not True:
        raise ValueError("冻结配置尚未通过校验，不能执行")
    verify_catalog_evidence(output, manifest)
    if "execution_started_utc" in manifest or "completed_utc" in manifest or (output / "reports").exists() or (output / "events.jsonl").exists():
        raise ValueError("冻结运行已经执行或留有部分证据；请新建输出目录，不得覆盖")
    if manifest.get("host_skill_paths_disabled") is not None and discover_host_skills() != manifest["host_skill_paths_disabled"]:
        raise ValueError("宿主 Skill 目录清单已变化；需重新冻结并核查 catalog")
    snapshot = output / "snapshot"
    actual = file_inventory(snapshot)
    if actual != manifest["snapshot_sha256"]:
        raise ValueError("冻结 snapshot 哈希不匹配")
    if digest(output / "bin/codex") != manifest["wrapper"]["sha256"]:
        raise ValueError("冻结 wrapper 哈希不匹配")
    if digest(skill_up) != manifest["skill_up_sha256"]:
        raise ValueError("skill-up 二进制与冻结记录不匹配")
    if manifest.get("codex_binary_sha256") and digest(Path(manifest["codex_binary"])) != manifest["codex_binary_sha256"]:
        raise ValueError("Codex 启动文件哈希与冻结记录不匹配")
    if captured([manifest["codex_binary"], "--version"]) != manifest["codex"]:
        raise ValueError("Codex 版本与冻结记录不匹配")
    command = [str(skill_up), "--config", str(snapshot / "user-config.yaml"),
               "run", str(snapshot / "evals/eval.yaml"), "--output-dir", str(output / "reports"),
               "--event-log", str(output / "events.jsonl"), "--no-delete"]
    # Reserve the run before writing any execution metadata. Concurrent
    # --run-prepared invocations cannot both dispatch from one snapshot.
    with (output / "run.log").open("x") as log:
        write_json(output / "command.json", command)
        manifest["execution_started_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        write_json(output / "manifest.json", manifest)
        print(f"启动真实定向运行：{', '.join(manifest['cases'])}；证据 {output}", flush=True)
        result = subprocess.run(command, cwd=snapshot, env=frozen_environment(output),
                                stdout=log, stderr=subprocess.STDOUT)
    manifest["completed_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    manifest["exit_code"] = result.returncode
    write_json(output / "manifest.json", manifest)
    audit_outputs(output)
    print(f"运行结束 exit={result.returncode}；证据 {output}", flush=True)
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, help="源仓库根目录")
    parser.add_argument("--skill", type=Path, help="默认使用当前仓库的 skills/goal-prompt")
    parser.add_argument("--output", type=Path, help="默认在 .eval-work/ 下创建独立运行目录")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--cases", nargs="+", help="指定一个或多个 case ID")
    selection.add_argument("--all", action="store_true", help="运行配置中声明的全部用例")
    parser.add_argument("--model", help="本次 Codex 执行模型，默认取 eval.yaml")
    parser.add_argument("--effort", choices=("low", "medium", "high", "xhigh"),
                        help="被测模型推理深度，默认 medium")
    parser.add_argument("--skill-up", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--invoke-skill", action="store_true", help="给首个用户回合加统一显式调用前缀，原始输入另存于 manifest")
    parser.add_argument("--run-prepared", action="store_true", help="校验并执行已有冻结 snapshot，拒绝覆盖执行证据")
    args = parser.parse_args()
    repo = (args.repo or Path(__file__).resolve().parents[3]).resolve()
    version_file = repo / "evals/skill-up/.skill-up-version"
    source_skill = args.skill or repo / "skills/goal-prompt"
    if args.output:
        output = args.output.resolve()
    else:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        output = repo / ".eval-work" / f"run-{stamp}"
    if args.run_prepared:
        if not args.output or any((args.prepare_only, args.skill, args.cases, args.all,
                                   args.invoke_skill, args.model, args.effort)):
            parser.error("--run-prepared 需要 --output，只可附加 --repo 或 --skill-up")
        try:
            reject_skill_symlinks(output / "snapshot")
            manifest = json.loads((output / "manifest.json").read_text())
            if digest(Path(__file__)) != manifest["runner_sha256"]:
                raise ValueError("冻结 runner 与当前版本不同；请用当前版本重新准备")
            if manifest["skill_up"] != f"skill-up version {version_file.read_text().strip()}":
                raise ValueError("冻结的 skill-up 版本已变；请用当前版本重新准备")
            binary = args.skill_up or shutil.which("skill-up")
            if not binary:
                raise ValueError("请安装 skill-up，或通过 --skill-up 指定二进制")
            return run_frozen(output, Path(binary).resolve(), manifest)
        except (OSError, ValueError, KeyError) as error:
            parser.error(str(error))
    if not (args.cases or args.all):
        parser.error("用 --cases 选题，或用 --all 跑全量")
    try:
        # Check the supplied root before resolve() hides a root symlink.
        reject_skill_symlinks(source_skill)
    except ValueError as error:
        parser.error(str(error))
    skill = source_skill.resolve()
    if output.exists():
        parser.error("输出目录必须不存在；不得覆盖冻结证据或复用旧运行产物")
    if not (skill / "SKILL.md").is_file():
        parser.error("--skill 必须指向包含 SKILL.md 的目录")
    # Only preparing eval configuration needs the optional PyYAML dependency.
    import yaml

    binary = args.skill_up or shutil.which("skill-up")
    if not binary:
        parser.error("请安装 skill-up，或通过 --skill-up 指定二进制")
    skill_up = Path(binary).resolve()
    codex = shutil.which("codex")
    if not codex:
        parser.error("未安装 codex")
    expected_version = version_file.read_text().strip()
    try:
        skill_up_version = captured([str(skill_up), "--version"])
    except (OSError, subprocess.CalledProcessError):
        parser.error("无法运行 skill-up，请检查 --skill-up 或 PATH")
    if skill_up_version != f"skill-up version {expected_version}":
        parser.error(f"本仓库要求 skill-up {expected_version}，当前为 {skill_up_version}")
    # Reject deterministic selection/version/input errors before owning an output directory.
    config_source = repo / "evals/skill-up/eval.yaml"
    config_bytes = config_source.read_bytes()
    config = yaml.safe_load(config_bytes)
    codex_version = captured([codex, "--version"])
    config["engine"]["version"] = codex_version.removeprefix("codex-cli ")
    if args.model:
        config["engine"]["model"]["name"] = args.model
    execution_model = config["engine"]["model"]["name"]
    effort = args.effort or DEFAULT_EFFORT
    cases = args.cases or [Path(filename).stem for filename in config["cases"]["files"]]
    if len(set(cases)) != len(cases):
        parser.error("用例 ID 不可重复")
    selected = []
    inputs = {}
    source_cases = {}
    prepared_cases = {}
    judge_efforts = {}
    for case in cases:
        if Path(case).name != case or case in {".", ".."}:
            parser.error(f"无效 case ID: {case}")
        path = repo / "evals/skill-up/cases" / (case + ".yaml")
        if not path.is_file():
            parser.error(f"未知 case: {case}")
        source_cases[case] = path.read_bytes()
        original = yaml.safe_load(source_cases[case])
        members = original.get("judges", [original.get("judge", {})])
        for member in members:
            engine = member.get("engine") or {}
            if engine.get("name") == "codex":
                engine["version"] = config["engine"]["version"]
        try:
            judge_plan = case_judge_plan(config, original, config["engine"]["version"])
        except ValueError as error:
            parser.error(str(error))
        for member in judge_plan["members"]:
            engine = member["engine"]
            if not engine or engine["name"] != "codex" or not engine["model"]["name"]:
                continue
            judge_model = engine["model"]["name"]
            is_gpt_62 = judge_model == "gpt-6.2" or judge_model.startswith("gpt-6.2-")
            judge_efforts[judge_model] = "medium" if is_gpt_62 else DEFAULT_JUDGE_EFFORT
        original_input = copy.deepcopy(original["input"])
        if args.invoke_skill:
            if "prompt" in original["input"]:
                original["input"]["prompt"] = INVOCATION_PREFIX + original["input"]["prompt"]
            else:
                for turn in original["input"].get("turns", []):
                    if turn.get("role") == "user":
                        turn["content"] = INVOCATION_PREFIX + turn["content"]
                        break
                else:
                    parser.error(f"case {case} 缺少可显式调用的用户回合")
        inputs[case] = {"original": original_input, "dispatched": original["input"]}
        prepared_cases[case] = original
        selected.append("skill-up/cases/" + path.name)
    if execution_model in judge_efforts and effort != judge_efforts[execution_model]:
        parser.error(f"执行和判分共用 {execution_model}；请用 --effort {judge_efforts[execution_model]} 固定相同深度")
    source_trees = {"target/goal-prompt": skill, "skill-up/fixtures": repo / "evals/skill-up/fixtures"}
    try:
        source_inventories = {relative: file_inventory(source) for relative, source in source_trees.items()}
    except ValueError as error:
        parser.error(str(error))
    output.mkdir(parents=True)
    shutil.copy2(Path(__file__), output / "run-targeted.py")
    snapshot = output / "snapshot"
    snapshot.mkdir()
    (snapshot / "evals").mkdir()
    copy_skill_tree(skill, snapshot / "target/goal-prompt")
    shutil.copy2(snapshot / "target/goal-prompt/SKILL.md", snapshot / "SKILL.md")
    shutil.copytree(repo / "evals/skill-up/cases", snapshot / "skill-up/cases")
    shutil.copytree(repo / "evals/skill-up/fixtures", snapshot / "skill-up/fixtures")
    # Fail visibly if preparation raced with a source edit; retain the partial evidence.
    try:
        for relative, source in source_trees.items():
            if (file_inventory(source) != source_inventories[relative]
                    or file_inventory(snapshot / relative) != source_inventories[relative]):
                parser.error(f"准备期间 {relative} 已变化；请使用新的输出目录重新冻结，尚未派发模型")
    except ValueError as error:
        parser.error(str(error))
    if config_source.read_bytes() != config_bytes:
        parser.error("准备期间 eval.yaml 已变化；请使用新的输出目录重新冻结，尚未派发模型")
    case_judges = {}
    for case in cases:
        path = snapshot / "skill-up/cases" / (case + ".yaml")
        if (path.read_bytes() != source_cases[case]
                or (repo / "evals/skill-up/cases" / path.name).read_bytes() != source_cases[case]):
            parser.error(f"准备期间 case {case} 已变化；请使用新的输出目录重新冻结，尚未派发模型")
        # Resolve the manifest identity from the actual copied case, before input decoration.
        case_judges[case] = case_judge_plan(config, prepared_cases[case], config["engine"]["version"])
        if args.invoke_skill or prepared_cases[case] != yaml.safe_load(path.read_bytes()):
            shutil.copy2(path, path.with_name(case + ".original.yaml"))
            path.write_text(yaml.safe_dump(prepared_cases[case], allow_unicode=True, sort_keys=False))
    config["skills"] = [{"source": "local_path", "path": "target/goal-prompt"}]
    config["cases"]["files"] = selected
    config["cases"]["parallelism"] = 1
    config["cases"]["defaults"]["collect_artifacts"] = [".goal-task/**/*.md"]
    config["benchmark"] = {"enabled": False}
    config_path = snapshot / "evals/eval.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
    user_config = snapshot / "user-config.yaml"
    user_config.write_text("{}\n")
    wrapper_dir = output / "bin"
    wrapper_dir.mkdir()
    host_paths = discover_host_skills()
    wrapper = make_wrapper(wrapper_dir, codex, host_paths, execution_model, effort, judge_efforts)
    catalog = catalog_preflight(output, codex, wrapper["exec_flags"], snapshot / "target/goal-prompt")
    env = frozen_environment(output)
    files = file_inventory(snapshot)
    manifest = {
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "python": sys.version, "pyyaml": yaml.__version__,
        "skill_up": skill_up_version, "skill_up_sha256": digest(skill_up),
        "codex": codex_version, "codex_binary": codex, "codex_binary_sha256": digest(Path(codex)),
        "skill_up_credentials_file_present": (Path.home() / ".skill-up/credentials.yaml").exists(),
        "runner_sha256": digest(Path(__file__)), "engine": config["engine"], "judge": config.get("judge"),
        "case_judges": case_judges, "judge_scope": "judge is global defaults; case_judges records effective configured identities, not runtime observations",
        "reasoning_effort": effort, "judge_reasoning_efforts": judge_efforts, "cases": cases,
        "source_config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "source_case_sha256": {case: hashlib.sha256(content).hexdigest() for case, content in source_cases.items()},
        "invocation_mode": "explicit" if args.invoke_skill else "natural",
        "invocation_prefix": INVOCATION_PREFIX if args.invoke_skill else None,
        "case_inputs": inputs, "host_skill_paths_disabled": host_paths, "catalog_preflight": catalog,
        "retry_policy": config["cases"]["retry_policy"], "defaults": config["cases"]["defaults"],
        "wrapper": wrapper, "snapshot_sha256": files,
        "isolation": "每 case 使用 skill-up 新工作区；沿用当前授权登录，HOME/CODEX_HOME 均未改写。显式禁用已发现宿主 Skill（含符号链接）并静态核查 catalog 仅含 workspace target；禁附加能力，实际运行另审计；非 OS hermetic。",
        "evidence_limit": "这是 prompt-level with-Skill 定向实测；不证明目标实际执行或 Claude Code 运行兼容。",
    }
    write_json(output / "manifest.json", manifest)
    cli = [str(skill_up), "--config", str(user_config)]
    for command, name in (([*cli, "validate", str(config_path)], "validate"),
                          ([*cli, "run", str(config_path), "--dry-run"], "dry-run")):
        result = subprocess.run(command, cwd=snapshot, env=env, capture_output=True, text=True)
        (output / (name + ".log")).write_text(result.stdout + result.stderr)
        if result.returncode:
            print(f"{name} 失败，证据：{output}", flush=True)
            return result.returncode
    manifest["validated"] = True
    write_json(output / "manifest.json", manifest)
    if args.prepare_only:
        print(f"冻结完成（未调用模型）：{output}")
        return 0
    return run_frozen(output, skill_up, manifest)


if __name__ == "__main__":
    raise SystemExit(main())
