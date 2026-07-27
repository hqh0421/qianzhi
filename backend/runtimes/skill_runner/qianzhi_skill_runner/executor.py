"""受限 Skill 包解压、脚本执行和产物收集。"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from uuid import uuid4

from qianzhi_skill_runner.config import RunnerSettings
from qianzhi_skill_runner.models import SkillRunArtifact, SkillRunRequest, SkillRunResponse

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class SkillRunError(ValueError):
    pass


@contextmanager
def _temporary_run_directory(settings: RunnerSettings, run_id: str):
    temp_root = Path(settings.temp_root).resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    run_root = temp_root / f"qianzhi-skill-{run_id}-{uuid4().hex}"
    run_root.mkdir(mode=0o700 if os.name != "nt" else 0o777)
    try:
        yield run_root
    finally:
        shutil.rmtree(run_root, ignore_errors=True)


def _decode_package(request: SkillRunRequest, settings: RunnerSettings) -> bytes:
    try:
        data = base64.b64decode(request.package_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SkillRunError("Skill package is not valid Base64") from exc
    if len(data) > settings.max_package_bytes:
        raise SkillRunError("Skill package exceeds the configured size limit")
    if hashlib.sha256(data).hexdigest() != request.package_sha256:
        raise SkillRunError("Skill package SHA-256 mismatch")
    return data


def _validate_archive_path(raw_path: str) -> PurePosixPath:
    if not raw_path or "\x00" in raw_path or "\\" in raw_path:
        raise SkillRunError("Skill package contains an unsafe path")
    path = PurePosixPath(raw_path)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise SkillRunError("Skill package contains an unsafe path")
    return path


def _safe_extract(package: bytes, destination: Path, settings: RunnerSettings) -> None:
    try:
        archive_buffer = io.BytesIO(package)
        archive = zipfile.ZipFile(archive_buffer)
    except zipfile.BadZipFile as exc:
        raise SkillRunError("Skill package is not a valid ZIP archive") from exc
    with archive_buffer, archive:
        infos = [item for item in archive.infolist() if not item.is_dir()]
        if len(infos) > settings.max_archive_entries:
            raise SkillRunError("Skill package contains too many files")
        if sum(max(item.file_size, 0) for item in infos) > settings.max_uncompressed_bytes:
            raise SkillRunError("Skill package exceeds the uncompressed size limit")
        seen: set[str] = set()
        for info in infos:
            relative = _validate_archive_path(info.filename)
            normalized = relative.as_posix()
            if normalized in seen:
                raise SkillRunError("Skill package contains duplicate paths")
            seen.add(normalized)
            file_type = (info.external_attr >> 16) & 0o170000
            if file_type not in {0, stat.S_IFREG}:
                raise SkillRunError("Skill package contains a link or special file")
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info, "r") as source, target.open("wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)


def _resolve_entrypoint(package_dir: Path, raw_entrypoint: str) -> Path:
    relative = _validate_archive_path(raw_entrypoint)
    if relative.suffix.lower() != ".py":
        raise SkillRunError("Only Python .py entrypoints are supported")
    entrypoint = package_dir.joinpath(*relative.parts).resolve()
    package_root = package_dir.resolve()
    if package_root not in entrypoint.parents or not entrypoint.is_file() or entrypoint.is_symlink():
        raise SkillRunError("Skill entrypoint does not exist inside the package")
    return entrypoint


def _limit_child_process(settings: RunnerSettings, timeout_seconds: int) -> None:
    if sys.platform == "win32":
        return
    import resource

    cpu_seconds = max(1, min(timeout_seconds, settings.max_timeout_seconds))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
    resource.setrlimit(resource.RLIMIT_AS, (settings.max_memory_bytes, settings.max_memory_bytes))
    resource.setrlimit(resource.RLIMIT_FSIZE, (settings.max_artifact_bytes, settings.max_artifact_bytes))
    if hasattr(resource, "RLIMIT_NPROC"):
        resource.setrlimit(resource.RLIMIT_NPROC, (settings.max_processes, settings.max_processes))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))


def _read_log(path: Path, limit: int) -> str:
    data = path.read_bytes()[: limit + 1]
    truncated = len(data) > limit
    text = data[:limit].decode("utf-8", errors="replace")
    return f"{text}\n...[truncated]" if truncated else text


def _collect_artifacts(output_dir: Path, settings: RunnerSettings) -> list[SkillRunArtifact]:
    files = sorted(path for path in output_dir.rglob("*") if path.is_file())
    if len(files) > settings.max_output_files:
        raise SkillRunError("Skill produced too many output files")
    artifacts: list[SkillRunArtifact] = []
    total_size = 0
    for path in files:
        if path.is_symlink():
            raise SkillRunError("Skill output contains a symbolic link")
        resolved = path.resolve()
        if output_dir.resolve() not in resolved.parents:
            raise SkillRunError("Skill output escapes the output directory")
        size = path.stat().st_size
        if size > settings.max_artifact_bytes:
            raise SkillRunError(f"Skill output exceeds the per-file limit: {path.name}")
        total_size += size
        if total_size > settings.max_total_artifact_bytes:
            raise SkillRunError("Skill outputs exceed the total size limit")
        content = path.read_bytes()
        relative_path = path.relative_to(output_dir).as_posix()
        artifacts.append(
            SkillRunArtifact(
                path=relative_path,
                mimeType=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                size=size,
                sha256=hashlib.sha256(content).hexdigest(),
                contentBase64=base64.b64encode(content).decode("ascii"),
            )
        )
    return artifacts


def execute_skill(request: SkillRunRequest, settings: RunnerSettings) -> SkillRunResponse:
    started = time.monotonic()
    if not all(_SAFE_ID_RE.fullmatch(value) for value in (request.run_id, request.workspace_id, request.skill_id)):
        raise SkillRunError("runId, workspaceId and skillId contain unsupported characters")
    package = _decode_package(request, settings)
    timeout_seconds = min(request.timeout_seconds, settings.max_timeout_seconds)

    with _temporary_run_directory(settings, request.run_id) as root:
        package_dir = root / "package"
        input_dir = root / "inputs"
        output_dir = root / "outputs"
        directory_mode = 0o700 if os.name != "nt" else 0o777
        package_dir.mkdir(mode=directory_mode)
        input_dir.mkdir(mode=directory_mode)
        output_dir.mkdir(mode=directory_mode)
        _safe_extract(package, package_dir, settings)
        entrypoint = _resolve_entrypoint(package_dir, request.entrypoint)
        input_data = json.dumps(request.parameters, ensure_ascii=False).encode("utf-8")
        if len(input_data) > settings.max_input_bytes:
            raise SkillRunError("Skill input exceeds the configured size limit")
        input_path = input_dir / "input.json"
        input_path.write_bytes(input_data)
        stdout_path = root / "stdout.log"
        stderr_path = root / "stderr.log"
        child_env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(package_dir),
            "QIANZHI_SKILL_RUN_ID": request.run_id,
            "QIANZHI_SKILL_INPUT": str(input_path),
            "QIANZHI_SKILL_OUTPUT_DIR": str(output_dir),
        }
        timed_out = False
        with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
            process = subprocess.Popen(
                [sys.executable, "-B", str(entrypoint)],
                cwd=package_dir,
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
                start_new_session=True,
                preexec_fn=(
                    (lambda: _limit_child_process(settings, timeout_seconds))
                    if sys.platform != "win32"
                    else None
                ),
            )
            try:
                exit_code = process.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                if sys.platform != "win32":
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                exit_code = process.wait(timeout=5)
            finally:
                if sys.platform != "win32":
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

        stdout = _read_log(stdout_path, settings.max_log_bytes)
        stderr = _read_log(stderr_path, settings.max_log_bytes)
        artifacts = _collect_artifacts(output_dir, settings)
        duration_ms = round((time.monotonic() - started) * 1000)
        succeeded = exit_code == 0 and not timed_out
        return SkillRunResponse(
            runId=request.run_id,
            status="succeeded" if succeeded else "failed",
            exitCode=exit_code,
            durationMs=duration_ms,
            stdout=stdout,
            stderr=stderr,
            artifacts=artifacts,
            error=(
                "Skill execution timed out"
                if timed_out
                else ""
                if succeeded
                else f"Skill exited with code {exit_code}"
            ),
        )
