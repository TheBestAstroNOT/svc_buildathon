"""Build the Railway upload directory from explicitly selected backend files."""

import shutil
import subprocess
from pathlib import Path
from tempfile import mkdtemp

from prepare_intelligence import COMMIT, ROOT, prepare

MODEL_FILES = (
    "lead_model_calibrated.joblib",
    "model_metadata.json",
    "calibration_metadata.json",
)


def stage() -> Path:
    prepare()
    output = Path(mkdtemp(prefix="railway-", dir=ROOT / "backend/generated"))
    deployment = ROOT / "backend/deploy"
    for name in ("Dockerfile", "railway.toml"):
        shutil.copyfile(deployment / name, output / name)
    app = ROOT / "backend/app"
    (output / "backend/app").mkdir(parents=True)
    for source in app.glob("*.py"):
        shutil.copyfile(source, output / "backend/app" / source.name)
    for name in ("requirements.txt", "requirements-intelligence.txt"):
        shutil.copyfile(ROOT / "backend" / name, output / "backend" / name)

    # Use the verified copies corresponding to tracked paths in the pinned commit.
    files = subprocess.check_output(
        ["git", "ls-tree", "-rz", "--name-only", COMMIT + ":backend", "intelligence"],
        cwd=ROOT,
    ).decode("utf-8")
    for name in files.split("\0"):
        if name.endswith(".py"):
            target = output / "backend" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / ".venv" / name, target)

    model_dir = output / "artifacts/models"
    model_dir.mkdir(parents=True)
    for name in MODEL_FILES:
        shutil.copyfile(ROOT / "artifacts/models" / name, model_dir / name)
    return output


if __name__ == "__main__":
    print(stage())
