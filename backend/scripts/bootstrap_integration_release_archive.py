"""Create or re-sign the repository baseline integration release archive."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.services.integration_catalog_service import list_all_catalog_releases  # noqa: E402
from app.services.integration_release_artifact_service import (  # noqa: E402
    build_release_manifest,
    build_scan_report,
    build_signature_payload,
    canonical_json_bytes,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh-signatures", action="store_true")
    args = parser.parse_args()
    root = BACKEND_ROOT / "integration_release_archive"
    trusted_path = root / "trusted_keys.json"
    if trusted_path.exists() and not args.refresh_signatures:
        parser.error("baseline exists; pass --refresh-signatures for an intentional format/key rotation")
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = "qianzhi-integration-release-2026-08-v2"
    signed_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    root.mkdir(parents=True, exist_ok=True)
    trusted_path.write_text(
        json.dumps(
            {
                "schemaVersion": 2,
                "keys": {
                    key_id: {
                        "algorithm": "Ed25519",
                        "publicKey": base64.b64encode(public_key).decode("ascii"),
                        "status": "retired",
                        "validFrom": signed_at,
                        "validUntil": signed_at,
                        "retiredReason": (
                            "Repository baseline signing key was memory-only and discarded after publication."
                        ),
                    }
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for plugin_id, release in list_all_catalog_releases():
        target = root / plugin_id / release.version
        target.mkdir(parents=True, exist_ok=True)
        manifest = build_release_manifest(plugin_id, release)
        scan = build_scan_report(manifest)
        manifest_sha256 = scan["manifestSha256"]
        scan_sha256 = hashlib.sha256(canonical_json_bytes(scan)).hexdigest()
        signature_payload = build_signature_payload(
            key_id=key_id,
            signed_at=signed_at,
            manifest_sha256=manifest_sha256,
            scan_sha256=scan_sha256,
        )
        (target / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (target / "scan.json").write_text(json.dumps(scan, indent=2) + "\n", encoding="utf-8")
        (target / "signature.json").write_text(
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
