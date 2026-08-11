"""Publish one scanned and signed immutable integration release archive."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.integration_catalog_service import get_catalog_release  # noqa: E402
from app.services.integration_release_artifact_service import (  # noqa: E402
    build_release_manifest,
    build_scan_report,
    build_signature_payload,
    canonical_json_bytes,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("plugin_id")
    parser.add_argument("version")
    parser.add_argument("--key-id", default=os.getenv("INTEGRATION_RELEASE_SIGNING_KEY_ID", ""))
    parser.add_argument("--archive-root", type=Path, default=BACKEND_ROOT / "integration_release_archive")
    args = parser.parse_args()
    encoded_key = os.getenv("INTEGRATION_RELEASE_SIGNING_KEY", "").strip()
    if not encoded_key or not args.key_id:
        parser.error("INTEGRATION_RELEASE_SIGNING_KEY and --key-id are required")
    release = get_catalog_release(args.plugin_id, args.version)
    if release is None:
        parser.error("release is not present in the immutable catalog history")
    trusted_path = args.archive_root / "trusted_keys.json"
    try:
        trusted = json.loads(trusted_path.read_text(encoding="utf-8"))
        key_record = trusted["keys"][args.key_id]
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        parser.error(f"signing key is not present in trusted_keys.json: {exc}")
    if key_record.get("algorithm") != "Ed25519" or key_record.get("status") != "active":
        parser.error("new releases require an active trusted Ed25519 key")
    private_key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(encoded_key, validate=True))
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    if base64.b64decode(key_record["publicKey"], validate=True) != public_key:
        parser.error("private key does not match the trusted public key")
    manifest = build_release_manifest(args.plugin_id, release)
    scan = build_scan_report(manifest)
    signed_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    signature_payload = build_signature_payload(
        key_id=args.key_id,
        signed_at=signed_at,
        manifest_sha256=scan["manifestSha256"],
        scan_sha256=hashlib.sha256(canonical_json_bytes(scan)).hexdigest(),
    )
    target = args.archive_root / args.plugin_id / args.version
    target.mkdir(parents=True, exist_ok=True)
    paths = [target / name for name in ("manifest.json", "scan.json", "signature.json")]
    if any(path.exists() for path in paths):
        parser.error("release archive already exists; version archives are immutable")
    paths[0].write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths[1].write_text(json.dumps(scan, indent=2) + "\n", encoding="utf-8")
    paths[2].write_text(
        json.dumps(
            {
                **signature_payload,
                "signature": base64.b64encode(private_key.sign(canonical_json_bytes(signature_payload))).decode(
                    "ascii"
                ),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
