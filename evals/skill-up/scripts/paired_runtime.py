"""Provision the disposable Docker runtime and credential broker for strict A/B."""

from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid


SCRIPTS = Path(__file__).resolve().parent
IMAGE_ID = re.compile(r"sha256:[a-f0-9]{64}")
DOCKER_ID = re.compile(r"[a-f0-9]{64}")
PROXY_ENV = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
TMPFS = (
    "/tmp:rw,exec,nosuid,size=128m",
    "/workspace:rw,nosuid,size=512m",
    "/root/.codex:rw,nosuid,mode=700,size=256m",
    "/root/.codex/skills:ro,nosuid,mode=555,size=1m",
)


def _docker(binary, *args, check=True):
    return subprocess.run([binary, *args], check=check, capture_output=True, text=True, timeout=60)


def prepare_image(docker: str, source: Path, *, rebuild=False) -> tuple[str, str]:
    container = source / "evals/skill-up/scripts/baseline-container"
    checksum = hashlib.sha256()
    for name in ("Dockerfile", "api-broker.py", "codex-wrapper.py", "connect-proxy.py", "lock-network.sh"):
        checksum.update(name.encode() + b"\0" + (container / name).read_bytes())
    image_tag = "goal-prompt-ab:" + checksum.hexdigest()[:24]
    image = _docker(docker, "image", "inspect", "--format", "{{.Id}}", image_tag, check=False)
    if rebuild or image.returncode:
        subprocess.run([docker, "build", "--tag", image_tag, str(container)], check=True)
        image = _docker(docker, "image", "inspect", "--format", "{{.Id}}", image_tag)
    image_id = image.stdout.strip()
    if not IMAGE_ID.fullmatch(image_id):
        raise RuntimeError("Docker did not provide an immutable runtime image ID")
    version = _docker(docker, "run", "--rm", "--network", "none", "--entrypoint", "codex", image_id, "--version")
    match = re.fullmatch(r"codex-cli (\d+\.\d+\.\d+)", version.stdout.strip())
    if not match:
        raise RuntimeError(f"Unexpected Codex runtime version: {version.stdout.strip()!r}")
    return image_id, match[1]


def _await_broker(docker, broker):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        result = _docker(
            docker, "exec", broker, "python3", "-c",
            "import socket; socket.create_connection(('127.0.0.1', 3128), 1).close()",
            check=False,
        )
        if result.returncode == 0:
            return
        time.sleep(0.25)
    raise RuntimeError("Credential broker did not become ready")


@contextmanager
def isolated_runtime(
    root: Path, *, docker: str, image: str, auth_path: Path, model: str, effort: str,
    target_files: dict[str, str] | None, guard_path: Path = SCRIPTS / "baseline-docker.py",
):
    """Provide a fresh internal network and guarded Docker PATH for one phase."""
    root = root.resolve(strict=True)
    auth_path = auth_path.expanduser().resolve(strict=True)
    if not auth_path.is_file() or not os.access(auth_path, os.R_OK) or any(char in str(auth_path) for char in ',\r\n'):
        raise ValueError("Codex auth must be a readable file with a Docker-compatible path")
    if not IMAGE_ID.fullmatch(image):
        raise ValueError("An immutable Docker image ID is required")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", model):
        raise ValueError("Invalid Codex model ID")
    if effort not in ("none", "minimal", "low", "medium", "high", "xhigh", "max"):
        raise ValueError("Invalid Codex reasoning effort")
    bin_dir = root / "bin"
    bin_dir.mkdir()
    guard = bin_dir / "docker"
    shutil.copyfile(guard_path, guard)
    guard.chmod(0o700)
    name = "goal-prompt-ab-" + uuid.uuid4().hex[:24]
    network = None
    broker = None
    try:
        network = _docker(docker, "network", "create", "--internal", name).stdout.strip()
        broker = _docker(
            docker, "create", "--name", name + "-broker", "--network", "bridge", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--mount", f"type=bind,src={auth_path},dst=/run/secrets/codex-auth.json,readonly",
            "--env", f"BASELINE_MODEL={model}", "--env", f"BASELINE_EFFORT={effort}",
            "--entrypoint", "python3", image, "-B", "/opt/baseline/api-broker.py",
        ).stdout.strip()
        if not (DOCKER_ID.fullmatch(network) and DOCKER_ID.fullmatch(broker)):
            raise RuntimeError("Docker did not provide immutable network and broker IDs")
        _docker(docker, "network", "connect", name, broker)
        _docker(docker, "start", broker)
        _await_broker(docker, broker)
        broker_info = json.loads(_docker(docker, "inspect", broker).stdout)[0]
        ip = str(ipaddress.IPv4Address(broker_info["NetworkSettings"]["Networks"][name]["IPAddress"]))
        url = f"http://{ip}:3128/v1"
        options = ["--network", name, "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only"]
        for mount in TMPFS:
            options.extend(("--tmpfs", mount))
        for value in (f"BASELINE_API_BASE_URL={url}", f"BASELINE_MODEL={model}", f"BASELINE_EFFORT={effort}",
                      *(v + "=" for v in PROXY_ENV), "NO_PROXY=*", "no_proxy=*"):
            options.extend(("--env", value))
        spec = {
            "docker_binary": docker, "image_id": image, "network": name, "network_id": network,
            "broker_id": broker, "broker_ip": ip, "api_base_url": url, "model": model, "effort": effort,
            "create_extra_args": options,
            "after_start_command": ["docker", "exec", "--privileged", "{container_id}", "/opt/baseline/lock-network.sh", ip],
            "target_skill": {"path": "/workspace/.codex/skills/goal-prompt", "files": target_files}
            if target_files is not None else None,
        }
        (root / "isolation.json").write_text(json.dumps(spec, indent=2) + "\n")
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("CODEX_", "SKILL_UP_", "OPENAI_"))}
        env["GOAL_PROMPT_PAIRED_RUNTIME"] = str(root)
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", os.defpath)
        yield env
    finally:
        active_error = sys.exc_info()[1]
        problems = []

        def cleanup(*args, check=True):
            try:
                return _docker(docker, *args, check=check)
            except (OSError, subprocess.SubprocessError):
                problems.append("Docker " + " ".join(args))
                return None

        registry = root / "containers.json"
        if registry.exists():
            try:
                owned = json.loads(registry.read_text())
            except (OSError, ValueError):
                owned = None
            if not isinstance(owned, list):
                problems.append("Invalid isolation registry")
            else:
                for ident in owned:
                    if not isinstance(ident, str) or not DOCKER_ID.fullmatch(ident):
                        problems.append("Invalid container ID in isolation registry")
                        continue
                    present = cleanup("container", "inspect", ident, check=False)
                    if present is not None and present.returncode == 0:
                        cleanup("rm", "-f", ident)
        if broker and DOCKER_ID.fullmatch(broker):
            result = cleanup("logs", broker)
            if result is not None:
                try:
                    (root / "broker-events.jsonl").write_text(result.stdout + result.stderr)
                except OSError:
                    problems.append("Could not archive broker-events.jsonl")
            cleanup("rm", "-f", broker)
        if network and DOCKER_ID.fullmatch(network):
            cleanup("network", "rm", network)
        if problems:
            failure = "Paired runtime cleanup failed: " + ", ".join(problems)
            if active_error is not None:
                print(failure, file=sys.stderr)
            else:
                raise RuntimeError(failure)
