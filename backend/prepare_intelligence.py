"""Stage a verified, local-only copy of the reviewed intelligence handoff."""

import hashlib
import io
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "c3e5ce43d3aab4cd0e35a4db8c0eba898853ae33"
MODEL = "322f758ceb49fffbd0210a32fee4ae92c76abfaa21a3b8c73033d8d7f89d1dcb"


def prepare():
    archive = ROOT / "backend/generated/intelligence-v1.zip"
    files = {}
    with ZipFile(archive) as package:
        manifest = json.loads(package.read("MANIFEST_SHA256.json"))
        metadata = json.loads(package.read("PACKAGE_METADATA.json"))
        if metadata["source_commit"] != COMMIT or len(manifest["files"]) != 167:
            raise ValueError("Unexpected handoff revision")
        for item in manifest["files"]:
            content = package.read(item["path"])
            if (
                len(content) != item["bytes"]
                or hashlib.sha256(content).hexdigest() != item["sha256"]
            ):
                raise ValueError("Invalid handoff checksum")
        folder = ROOT / "artifacts/models"
        for name in (
            "lead_model_calibrated.joblib",
            "model_metadata.json",
            "calibration_metadata.json",
        ):
            files[folder / name] = package.read("artifacts/models/" + name)
        bundle = "lead_model_calibrated.joblib"
        calibration = json.loads(files[folder / "calibration_metadata.json"])
        if (
            hashlib.sha256(files[folder / bundle]).hexdigest() != MODEL
            or calibration["bundle_filename"] != bundle
            or calibration["bundle_sha256"] != MODEL
        ):
            raise ValueError("Unexpected calibrated model")

    # Only read code from the reviewed Git commit, never from the ZIP handoff.
    source = subprocess.check_output(
        ["git", "archive", "--format=zip", COMMIT + ":backend", "intelligence"],
        cwd=ROOT,
    )
    with ZipFile(io.BytesIO(source)) as package:
        for name in package.namelist():
            if name.endswith(".py"):
                files[ROOT / ".venv" / name] = package.read(name)
    for path, content in files.items():
        if path.exists() and path.read_bytes() != content:
            raise FileExistsError(f"Refusing to overwrite a different file at {path}")
    for path, content in files.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(content)
    print("Verified intelligence source and model for growthpilot-lead-v1")


if __name__ == "__main__":
    prepare()
