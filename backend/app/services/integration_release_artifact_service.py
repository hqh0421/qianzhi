"""Ed25519 verification and static scan evidence for integration releases."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.services.integration_catalog_service import get_catalog_release

_ARCHIVE_ROOT = Path(__file__).resolve().parents[2] / "integration_release_archive"
_PLUGIN_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_ACTION_ID = re.compile(r"^[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+$")
_MAX_ARTIFACT_BYTES = 128 * 1024
_ALLOWED_RELEASE_FILES = frozenset({"manifest.json", "scan.json", "signature.json"})
_SCANNER_VERSION = "qianzhi-integration-static-1"


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def build_release_manifest(plugin_id: str, release) -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "pluginId": plugin_id,
        "version": release.version,
        "actions": sorted(release.actions),
        "permissions": sorted(release.permissions),
        "dataClassifications": sorted(release.data_classifications),
        "releaseNotes": list(release.release_notes),
    }


def canonical_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return canonical_json_bytes(manifest)


def build_scan_report(manifest: dict[str, Any]) -> dict[str, Any]:
    plugin_id = str(manifest.get("pluginId") or "")
    version = str(manifest.get("version") or "")
    actions = manifest.get("actions")
    permissions = manifest.get("permissions")
    data = manifest.get("dataClassifications")
    notes = manifest.get("releaseNotes")
    if not _PLUGIN_ID.fullmatch(plugin_id) or not _SEMVER.fullmatch(version):
        raise ValueError("Integration release manifest identifiers failed static scanning.")
    if not isinstance(actions, list) or any(
        not isinstance(action, str) or not _ACTION_ID.fullmatch(action) or not action.startswith(f"{plugin_id}.")
        for action in actions
    ):
        raise ValueError("Integration release actions failed static scanning.")
    for values, label, limit in (
        (permissions, "permissions", 200),
        (data, "data classifications", 200),
        (notes, "release notes", 20),
    ):
        if (
            not isinstance(values, list)
            or len(values) > limit
            or any(not isinstance(value, str) or not value.strip() or len(value) > 2048 for value in values)
        ):
            raise ValueError(f"Integration release {label} failed static scanning.")
    manifest_sha256 = hashlib.sha256(canonical_manifest_bytes(manifest)).hexdigest()
    return {
        "schemaVersion": 1,
        "scannerVersion": _SCANNER_VERSION,
        "status": "passed",
        "manifestSha256": manifest_sha256,
        "checks": [
            "archive_file_allowlist",
            "catalog_manifest_match",
            "identifier_policy",
            "action_namespace_policy",
            "metadata_size_policy",
        ],
    }


def build_signature_payload(
    *, key_id: str, signed_at: str, manifest_sha256: str, scan_sha256: str
) -> dict[str, str | int]:
    return {
        "schemaVersion": 2,
        "algorithm": "Ed25519",
        "keyId": key_id,
        "signedAt": signed_at,
        "manifestSha256": manifest_sha256,
        "scanSha256": scan_sha256,
    }


class IntegrationReleaseArtifactService:
    def __init__(self, archive_root: Path | None = None):
        self._root = (archive_root or _ARCHIVE_ROOT).resolve()

    def verify(self, plugin_id: str, version: str) -> dict[str, str]:
        if not _PLUGIN_ID.fullmatch(plugin_id) or not _SEMVER.fullmatch(version):
            raise ValueError("Invalid integration release identifier.")
        release = get_catalog_release(plugin_id, version)
        if release is None:
            raise ValueError("The requested integration release is not archived in the catalog.")
        release_dir = (self._root / plugin_id / version).resolve()
        if self._root not in release_dir.parents:
            raise ValueError("Invalid integration release archive path.")
        self._check_release_directory(release_dir)
        manifest = self._read_json(release_dir / "manifest.json")
        scan = self._read_json(release_dir / "scan.json")
        signature_record = self._read_json(release_dir / "signature.json")
        trusted = self._read_json(self._root / "trusted_keys.json")
        expected = build_release_manifest(plugin_id, release)
        if manifest != expected:
            raise ValueError("The archived integration manifest does not match the catalog release.")
        expected_scan = build_scan_report(manifest)
        if scan != expected_scan:
            raise ValueError("Integration release static scan evidence is missing or invalid.")
        manifest_digest = expected_scan["manifestSha256"]
        scan_digest = hashlib.sha256(canonical_json_bytes(scan)).hexdigest()
        key_id = str(signature_record.get("keyId") or "")
        signed_at = str(signature_record.get("signedAt") or "")
        expected_signature_payload = build_signature_payload(
            key_id=key_id,
            signed_at=signed_at,
            manifest_sha256=manifest_digest,
            scan_sha256=scan_digest,
        )
        unsigned_record = {key: value for key, value in signature_record.items() if key != "signature"}
        if unsigned_record != expected_signature_payload:
            raise ValueError("The integration release signature envelope is invalid.")
        key_record = (trusted.get("keys") or {}).get(key_id) if isinstance(trusted, dict) else None
        if not isinstance(key_record, dict) or key_record.get("algorithm") != "Ed25519":
            raise ValueError("The integration release signing key is not trusted.")
        key_status = str(key_record.get("status") or "")
        if key_status not in {"active", "retired"}:
            raise ValueError("The integration release signing key is revoked or disabled.")
        signed_time = self._parse_time(signed_at, "signature signedAt")
        valid_from = self._optional_time(key_record.get("validFrom"), "key validFrom")
        valid_until = self._optional_time(key_record.get("validUntil"), "key validUntil")
        if valid_from and signed_time < valid_from or valid_until and signed_time > valid_until:
            raise ValueError("The integration release was signed outside the key validity window.")
        try:
            public_bytes = base64.b64decode(str(key_record["publicKey"]), validate=True)
            signature = base64.b64decode(str(signature_record["signature"]), validate=True)
            public_key = Ed25519PublicKey.from_public_bytes(public_bytes)
            public_key.verify(signature, canonical_json_bytes(expected_signature_payload))
        except (KeyError, ValueError, InvalidSignature) as exc:
            raise ValueError("The integration release signature is invalid.") from exc
        return {
            "pluginId": plugin_id,
            "version": version,
            "keyId": key_id,
            "keyStatus": key_status,
            "signedAt": signed_at,
            "manifestSha256": manifest_digest,
            "scanSha256": scan_digest,
            "scanStatus": "passed",
            "status": "verified",
        }

    @staticmethod
    def _check_release_directory(path: Path) -> None:
        try:
            entries = list(path.iterdir())
        except OSError as exc:
            raise ValueError("Integration release artifact directory is missing.") from exc
        if any(entry.is_symlink() for entry in entries):
            raise ValueError("Integration release archives cannot contain symbolic links.")
        names = {entry.name for entry in entries if entry.is_file()}
        if names != _ALLOWED_RELEASE_FILES or any(not entry.is_file() for entry in entries):
            raise ValueError("Integration release archive contains unexpected files.")

    @staticmethod
    def _parse_time(value: Any, label: str) -> datetime:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid integration release {label}.") from exc
        if parsed.tzinfo is None:
            raise ValueError(f"Invalid integration release {label}.")
        return parsed.astimezone(UTC)

    @classmethod
    def _optional_time(cls, value: Any, label: str) -> datetime | None:
        return cls._parse_time(value, label) if value else None

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        try:
            if path.is_symlink() or path.stat().st_size > _MAX_ARTIFACT_BYTES:
                raise ValueError("Integration release artifact exceeds the safety policy.")
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Integration release artifact is missing or malformed.") from exc
        if not isinstance(payload, dict):
            raise ValueError("Integration release artifact must be a JSON object.")
        return payload
