from __future__ import annotations

import hashlib
import io
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx
import yaml

from app.config import settings
from app.libs.outbound_url import validate_outbound_url

_MAX_ARCHIVE_ENTRIES = 1000
_MAX_UNCOMPRESSED_BYTES = 80 * 1024 * 1024
_MAX_SKILL_MD_BYTES = 1024 * 1024
_MAX_TEXT_RESOURCE_BYTES = 1024 * 1024
_MAX_STORED_TEXT_BYTES = 8 * 1024 * 1024
_MAX_REDIRECTS = 3
_TEXT_EXTENSIONS = {
    ".css",
    ".csv",
    ".html",
    ".js",
    ".json",
    ".jsx",
    ".md",
    ".ps1",
    ".py",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
_HEADING_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)


class SkillImportError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class ImportedSkillPackage:
    name: str
    description: str
    content: str
    version: str = ""
    source_path: str = "SKILL.md"
    content_hash: str = ""
    manifest: dict[str, Any] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)
    package_bytes: bytes = field(default=b"", repr=False)
    package_filename: str = "skill.zip"
    # Agent Skills 开放标准的 allowed-tools 声明（导入时展示，供使用者核验）
    allowed_tools: list[str] = field(default_factory=list)


def _skill_archive_filename(name: str) -> str:
    safe_name = re.sub(r"[^\w.-]+", "-", str(name or "skill").strip(), flags=re.UNICODE).strip("-.")
    return f"{(safe_name or 'skill')[:100]}.zip"


def _build_zip(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, data in sorted(files.items()):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return output.getvalue()


def create_manual_skill_package(name: str, description: str, content: str) -> ImportedSkillPackage:
    """Create the same portable ZIP representation used by remote Skill packages."""
    metadata = {"name": str(name).strip(), "description": str(description or "").strip()}
    frontmatter = yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False).strip()
    skill_md = f"---\n{frontmatter}\n---\n\n{str(content or '')}"
    return parse_skill_package(skill_md.encode("utf-8"), filename=_skill_archive_filename(name))


def create_legacy_skill_package(
    name: str,
    description: str,
    content: str,
    text_files: dict[str, str] | None = None,
) -> ImportedSkillPackage:
    """Materialize a pre-MinIO database Skill into a complete portable package."""
    try:
        base = parse_skill_package(str(content or "").encode("utf-8"), filename="SKILL.md")
    except SkillImportError:
        base = create_manual_skill_package(name, description, content)
    files: dict[str, bytes] = {"SKILL.md": base.content.encode("utf-8")}
    for path, value in (text_files or {}).items():
        safe_path = _safe_archive_path(str(path))
        if safe_path.casefold() == "skill.md":
            continue
        if isinstance(value, str):
            files[safe_path] = value.encode("utf-8")
    return parse_skill_package(_build_zip(files), filename=_skill_archive_filename(name))


def _safe_archive_path(value: str) -> str:
    if not value or "\x00" in value or "\\" in value:
        raise SkillImportError("unsafe_path", "Skill 包含不安全的文件路径")
    normalized = posixpath.normpath(value)
    if normalized in {"", ".", ".."} or normalized.startswith("/") or normalized.startswith("../"):
        raise SkillImportError("unsafe_path", "Skill 包含不安全的文件路径")
    return normalized


def _parse_skill_metadata(content: str) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    metadata: dict[str, Any] = {}
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) == 3:
            try:
                loaded = yaml.safe_load(parts[1])
            except yaml.YAMLError as exc:
                raise SkillImportError("invalid_frontmatter", "SKILL.md frontmatter 不是合法 YAML") from exc
            if isinstance(loaded, dict):
                metadata = loaded

    name = str(metadata.get("name") or "").strip()
    if not name:
        heading = _HEADING_RE.search(content)
        if heading:
            metadata["name"] = heading.group(1).strip()
            warnings.append("缺少 frontmatter.name，已使用一级标题兼容导入")
        else:
            raise SkillImportError("missing_name", "SKILL.md 必须声明 name 或一级标题")
    if not str(metadata.get("description") or "").strip():
        warnings.append("缺少 frontmatter.description，Agent 自动发现效果可能较差")

    # Agent Skills 开放标准的 allowed-tools 声明（10/FR-V2-2）：归一为字符串列表，
    # 供导入结果展示；千智不依据该声明扩权——沙箱配额仍由平台强制
    allowed_tools: list[str] = []
    raw_allowed = metadata.get("allowed-tools") or metadata.get("allowed_tools")
    if isinstance(raw_allowed, str):
        raw_allowed = [part.strip() for part in raw_allowed.split(",")]
    if isinstance(raw_allowed, list):
        allowed_tools = [str(item).strip() for item in raw_allowed if str(item).strip()]
    metadata["allowed_tools"] = allowed_tools
    return metadata, warnings


def _choose_skill_entry(paths: list[str], source_path: str = "") -> str:
    candidates = [path for path in paths if posixpath.basename(path).casefold() == "skill.md"]
    if not candidates:
        raise SkillImportError("missing_skill_md", "Skill 包必须包含 SKILL.md")
    requested = source_path.strip("/").replace("\\", "/")
    if requested:
        requested = requested.removesuffix("/SKILL.md").removesuffix("/skill.md").strip("/")
        matched = [path for path in candidates if posixpath.dirname(path).casefold().endswith(requested.casefold())]
        if not matched:
            raise SkillImportError("skill_path_not_found", f"未在包中找到指定 Skill 路径: {source_path}")
        candidates = matched
    return min(candidates, key=lambda path: (path.count("/"), len(path)))


def parse_skill_package(content: bytes, *, filename: str = "skill.zip", source_path: str = "") -> ImportedSkillPackage:
    """Validate a standard Agent Skill markdown file or zip-compatible package."""
    if not content:
        raise SkillImportError("empty_package", "Skill 内容为空")

    is_zip = zipfile.is_zipfile(io.BytesIO(content))
    if not is_zip:
        if len(content) > _MAX_SKILL_MD_BYTES:
            raise SkillImportError("skill_md_too_large", "SKILL.md 超过大小限制")
        try:
            skill_md = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SkillImportError("skill_md_not_utf8", "SKILL.md 必须使用 UTF-8 编码") from exc
        metadata, warnings = _parse_skill_metadata(skill_md)
        package_bytes = _build_zip({"SKILL.md": content})
        return ImportedSkillPackage(
            name=str(metadata["name"]).strip(),
            description=str(metadata.get("description") or "").strip(),
            allowed_tools=list(metadata.get("allowed_tools") or []),
            content=skill_md,
            version=str(metadata.get("version") or "").strip(),
            source_path=source_path or "SKILL.md",
            content_hash=hashlib.sha256(package_bytes).hexdigest(),
            manifest={
                "format": "agent-skill",
                "entryPath": source_path or "SKILL.md",
                "files": ["SKILL.md"],
                "metadata": metadata,
                "validationWarnings": warnings,
            },
            package_bytes=package_bytes,
            package_filename=_skill_archive_filename(str(metadata["name"])),
        )

    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise SkillImportError("invalid_archive", "Skill 包不是有效的 ZIP/.skill 文件") from exc

    with archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) > _MAX_ARCHIVE_ENTRIES:
            raise SkillImportError("too_many_entries", "Skill 包文件数量超过限制")
        if sum(max(info.file_size, 0) for info in infos) > _MAX_UNCOMPRESSED_BYTES:
            raise SkillImportError("archive_too_large", "Skill 包解压后超过大小限制")

        safe_infos: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            safe_path = _safe_archive_path(info.filename)
            if safe_path in safe_infos:
                raise SkillImportError("duplicate_path", "Skill 包包含重复文件路径")
            safe_infos[safe_path] = info

        entry_path = _choose_skill_entry(list(safe_infos), source_path)
        root = posixpath.dirname(entry_path)
        prefix = f"{root}/" if root else ""
        selected = {
            path.removeprefix(prefix): info
            for path, info in safe_infos.items()
            if not prefix or path.startswith(prefix)
        }
        entry_info = selected.get(posixpath.basename(entry_path))
        if entry_info is None or entry_info.file_size > _MAX_SKILL_MD_BYTES:
            raise SkillImportError("skill_md_too_large", "SKILL.md 超过大小限制")
        try:
            skill_md_bytes = archive.read(entry_info)
            skill_md = skill_md_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SkillImportError("skill_md_not_utf8", "SKILL.md 必须使用 UTF-8 编码") from exc
        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
            raise SkillImportError("invalid_archive", "读取 Skill 包失败") from exc

        metadata, warnings = _parse_skill_metadata(skill_md)
        text_files: dict[str, str] = {}
        package_files: dict[str, bytes] = {"SKILL.md": skill_md_bytes}
        binary_files: list[str] = []
        stored_text_bytes = 0
        entry_name = posixpath.basename(entry_path)
        for relative_path, info in sorted(selected.items()):
            if relative_path == entry_name:
                continue
            raw = archive.read(info)
            package_files[relative_path] = raw
            extension = posixpath.splitext(relative_path)[1].lower()
            if extension not in _TEXT_EXTENSIONS or info.file_size > _MAX_TEXT_RESOURCE_BYTES:
                binary_files.append(relative_path)
                continue
            try:
                decoded = raw.decode("utf-8")
            except UnicodeDecodeError:
                binary_files.append(relative_path)
                continue
            if stored_text_bytes + len(raw) > _MAX_STORED_TEXT_BYTES:
                binary_files.append(relative_path)
                warnings.append("文本资源总量超过按需加载上限，部分文件仅保留清单")
                continue
            text_files[relative_path] = decoded
            stored_text_bytes += len(raw)

    package_bytes = _build_zip(package_files)
    return ImportedSkillPackage(
        name=str(metadata["name"]).strip(),
        description=str(metadata.get("description") or "").strip(),
        allowed_tools=list(metadata.get("allowed_tools") or []),
        content=skill_md,
        version=str(metadata.get("version") or "").strip(),
        source_path=entry_path,
        content_hash=hashlib.sha256(package_bytes).hexdigest(),
        manifest={
            "format": "agent-skill-package",
            "entryPath": entry_path,
            "files": sorted(selected),
            "textResources": sorted(text_files),
            "binaryResources": binary_files,
            "metadata": metadata,
            "validationWarnings": list(dict.fromkeys(warnings)),
            "archiveFilename": filename,
        },
        files=text_files,
        package_bytes=package_bytes,
        package_filename=_skill_archive_filename(str(metadata["name"])),
    )


def build_skill_download_url(payload: dict[str, Any]) -> tuple[str, str, str]:
    source_type = str(payload.get("source_type") or "").strip().lower()
    source_path = str(payload.get("source_path") or "").strip()
    if source_type == "skillhub":
        registry_url = str(payload.get("registry_url") or "").strip().rstrip("/")
        namespace = str(payload.get("namespace") or "").strip()
        slug = str(payload.get("slug") or "").strip()
        version = str(payload.get("version") or "latest").strip()
        if not registry_url or not namespace or not slug:
            raise SkillImportError("invalid_source", "SkillHub 导入需要 registryUrl、namespace 和 slug")
        base = f"{registry_url}/api/v1/skills/{quote(namespace, safe='')}/{quote(slug, safe='')}"
        if version in {"", "latest"}:
            return f"{base}/tags/latest/download", version or "latest", source_path
        if re.fullmatch(r"v?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", version):
            return f"{base}/versions/{quote(version, safe='')}/download", version, source_path
        return f"{base}/tags/{quote(version, safe='')}/download", version, source_path

    source_url = str(payload.get("source_url") or "").strip()
    if not source_url:
        raise SkillImportError("invalid_source", "URL/GitHub 导入需要 sourceUrl")
    if source_type == "github":
        parsed = urlparse(source_url)
        parts = [part for part in parsed.path.split("/") if part]
        if parsed.hostname == "github.com" and len(parts) >= 5 and parts[2] == "blob":
            owner, repo, _blob, ref, *path_parts = parts
            raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{'/'.join(path_parts)}"
            return raw_url, ref, source_path or "/".join(path_parts)
        if parsed.hostname == "github.com" and len(parts) >= 5 and parts[2] == "tree":
            owner, repo, _tree, ref, *path_parts = parts
            archive_url = f"https://codeload.github.com/{owner}/{repo}/zip/{quote(ref, safe='')}"
            return archive_url, ref, source_path or "/".join(path_parts)
    return source_url, str(payload.get("version") or "").strip(), source_path


class WorkspaceSkillImportService:
    def __init__(self, *, client: httpx.AsyncClient | None = None):
        self._client = client

    async def search_registry(
        self, registry_url: str, query: str, *, auth_token: str = "", limit: int = 20
    ) -> list[dict[str, str]]:
        base = registry_url.strip().rstrip("/")
        if not base or not query.strip():
            raise SkillImportError("invalid_search", "Registry URL 和搜索词不能为空")
        url = f"{base}/api/v1/skills"
        await validate_outbound_url(url, allow_private_network=settings.integration_allow_private_network)
        client = self._client or httpx.AsyncClient(timeout=15.0, follow_redirects=False, trust_env=False)
        owns_client = self._client is None
        headers = {"Accept": "application/json"}
        if auth_token.strip():
            headers["Authorization"] = f"Bearer {auth_token.strip()}"
        try:
            response = await client.get(url, params={"search": query.strip(), "limit": max(1, min(limit, 50))}, headers=headers)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SkillImportError("registry_search_failed", f"Registry 搜索失败: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()
        items = payload if isinstance(payload, list) else payload.get("items", payload.get("data", [])) if isinstance(payload, dict) else []
        results: list[dict[str, str]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            namespace = str(item.get("namespace") or item.get("owner") or "global")
            slug = str(item.get("slug") or item.get("id") or "")
            if not slug:
                continue
            results.append({
                "namespace": namespace,
                "slug": slug,
                "name": str(item.get("name") or item.get("title") or slug),
                "description": str(item.get("description") or item.get("summary") or ""),
                "version": str(item.get("version") or item.get("latestVersion") or "latest"),
                "sourceUrl": str(item.get("url") or item.get("sourceUrl") or ""),
            })
        return results

    async def download_and_parse(self, payload: dict[str, Any]) -> ImportedSkillPackage:
        download_url, source_ref, source_path = build_skill_download_url(payload)
        auth_token = str(payload.get("auth_token") or "").strip()
        headers = {"Accept": "application/zip, application/octet-stream, text/markdown, text/plain"}
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"

        body, final_url, filename = await self._download(download_url, headers=headers)
        package = parse_skill_package(body, filename=filename, source_path=source_path)
        if not package.version:
            package.version = source_ref
        package.manifest["source"] = {
            "type": str(payload.get("source_type") or ""),
            "downloadUrl": final_url,
            "registryUrl": str(payload.get("registry_url") or ""),
            "namespace": str(payload.get("namespace") or ""),
            "slug": str(payload.get("slug") or ""),
            "sourceUrl": str(payload.get("source_url") or ""),
            "sourceRef": source_ref,
            "sourcePath": source_path,
        }
        return package

    async def _download(self, url: str, *, headers: dict[str, str]) -> tuple[bytes, str, str]:
        client = self._client or httpx.AsyncClient(timeout=30.0, follow_redirects=False, trust_env=False)
        owns_client = self._client is None
        current_url = url
        original = urlparse(url)
        original_origin = (original.scheme, original.hostname, original.port)
        try:
            for _ in range(_MAX_REDIRECTS + 1):
                await validate_outbound_url(
                    current_url,
                    allow_private_network=settings.integration_allow_private_network,
                )
                current = urlparse(current_url)
                request_headers = dict(headers)
                if (current.scheme, current.hostname, current.port) != original_origin:
                    request_headers.pop("Authorization", None)
                async with client.stream("GET", current_url, headers=request_headers) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise SkillImportError("invalid_redirect", "远程服务返回了无目标重定向")
                        current_url = urljoin(current_url, location)
                        continue
                    response.raise_for_status()
                    try:
                        content_length = int(response.headers.get("content-length") or 0)
                    except ValueError:
                        content_length = 0
                    if content_length > settings.skill_import_max_bytes:
                        raise SkillImportError("package_too_large", "远程 Skill 包超过下载大小限制")
                    chunks: list[bytes] = []
                    downloaded = 0
                    async for chunk in response.aiter_bytes():
                        downloaded += len(chunk)
                        if downloaded > settings.skill_import_max_bytes:
                            raise SkillImportError("package_too_large", "远程 Skill 包超过下载大小限制")
                        chunks.append(chunk)
                    filename = posixpath.basename(urlparse(current_url).path) or "skill.zip"
                    disposition = response.headers.get("content-disposition", "")
                    match = re.search(r'filename="?([^";]+)', disposition, re.IGNORECASE)
                    if match:
                        filename = match.group(1)
                    return b"".join(chunks), current_url, filename
            raise SkillImportError("too_many_redirects", "远程 Skill 下载重定向次数过多")
        except httpx.HTTPStatusError as exc:
            raise SkillImportError(
                "download_failed",
                f"远程 Skill 下载失败: HTTP {exc.response.status_code}",
            ) from exc
        except httpx.RequestError as exc:
            raise SkillImportError("download_failed", f"远程 Skill 下载失败: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()
