from __future__ import annotations

import io
import zipfile

import httpx
import pytest

from app.libs.outbound_url import OutboundUrlError, validate_outbound_url
from app.services.workspace_skill_import_service import (
    SkillImportError,
    WorkspaceSkillImportService,
    build_skill_download_url,
    parse_skill_package,
)


def _zip(files: dict[str, bytes | str]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, value in files.items():
            archive.writestr(path, value.encode("utf-8") if isinstance(value, str) else value)
    return output.getvalue()


def test_build_skillhub_latest_download_url():
    url, ref, source_path = build_skill_download_url(
        {
            "source_type": "skillhub",
            "registry_url": "https://skills.example.com/",
            "namespace": "team a",
            "slug": "pdf toolkit",
            "version": "latest",
        }
    )
    assert url == "https://skills.example.com/api/v1/skills/team%20a/pdf%20toolkit/tags/latest/download"
    assert ref == "latest"
    assert source_path == ""


def test_build_skillhub_version_download_url():
    url, ref, _ = build_skill_download_url(
        {
            "source_type": "skillhub",
            "registry_url": "https://skills.example.com",
            "namespace": "global",
            "slug": "pdf-toolkit",
            "version": "1.2.3",
        }
    )
    assert url.endswith("/versions/1.2.3/download")
    assert ref == "1.2.3"


def test_build_github_blob_raw_url():
    url, ref, source_path = build_skill_download_url(
        {
            "source_type": "github",
            "source_url": "https://github.com/acme/skills/blob/main/pdf/SKILL.md",
        }
    )
    assert url == "https://raw.githubusercontent.com/acme/skills/main/pdf/SKILL.md"
    assert ref == "main"
    assert source_path == "pdf/SKILL.md"


def test_parse_agent_skill_package_with_resources():
    package = parse_skill_package(
        _zip(
            {
                "repo-main/skills/pdf/SKILL.md": """---
name: pdf-toolkit
description: Process PDF documents safely
version: 1.2.3
---
# PDF Toolkit

Read references/guide.md when needed.
""",
                "repo-main/skills/pdf/references/guide.md": "# Guide\nUse the parser.",
                "repo-main/skills/pdf/scripts/run.py": "print('ok')\n",
                "repo-main/skills/pdf/assets/logo.png": b"\x89PNG\r\n",
                "repo-main/README.md": "outside selected skill",
            }
        ),
        filename="skills.zip",
        source_path="skills/pdf",
    )

    assert package.name == "pdf-toolkit"
    assert package.description == "Process PDF documents safely"
    assert package.version == "1.2.3"
    assert package.source_path == "repo-main/skills/pdf/SKILL.md"
    assert package.files["references/guide.md"].startswith("# Guide")
    assert package.files["scripts/run.py"] == "print('ok')\n"
    assert "assets/logo.png" in package.manifest["binaryResources"]
    assert "README.md" not in package.manifest["files"]
    assert len(package.content_hash) == 64


def test_parse_plain_skill_markdown_uses_frontmatter():
    package = parse_skill_package(
        b"---\nname: research\ndescription: Research workflow\n---\n# Research\n",
        filename="SKILL.md",
    )
    assert package.name == "research"
    assert package.manifest["format"] == "agent-skill"


def test_parse_package_rejects_zip_slip():
    content = _zip(
        {
            "../SKILL.md": "---\nname: bad\ndescription: bad\n---\n",
        }
    )
    with pytest.raises(SkillImportError) as exc_info:
        parse_skill_package(content)
    assert exc_info.value.code == "unsafe_path"


def test_parse_package_requires_skill_md():
    with pytest.raises(SkillImportError) as exc_info:
        parse_skill_package(_zip({"README.md": "hello"}))
    assert exc_info.value.code == "missing_skill_md"


@pytest.mark.asyncio
async def test_outbound_url_blocks_private_ip_by_default():
    with pytest.raises(OutboundUrlError):
        await validate_outbound_url("http://127.0.0.1:8080/mcp")


@pytest.mark.asyncio
async def test_outbound_url_allows_private_ip_when_deployment_opted_in():
    url = await validate_outbound_url(
        "http://127.0.0.1:8080/mcp",
        allow_private_network=True,
    )
    assert url.endswith("/mcp")


@pytest.mark.asyncio
async def test_remote_import_revalidates_redirect_and_drops_cross_origin_token():
    seen_authorization: list[str | None] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen_authorization.append(request.headers.get("authorization"))
        if request.url.host == "93.184.216.34":
            return httpx.Response(302, headers={"location": "https://1.1.1.1/SKILL.md"})
        return httpx.Response(
            200,
            content=b"---\nname: redirected\ndescription: Safe redirect\n---\n# Redirected\n",
            headers={"content-type": "text/markdown"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        package = await WorkspaceSkillImportService(client=client).download_and_parse(
            {
                "source_type": "url",
                "source_url": "https://93.184.216.34/skill.zip",
                "auth_token": "secret",
            }
        )

    assert package.name == "redirected"
    assert seen_authorization == ["Bearer secret", None]
