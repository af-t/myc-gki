import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KSUNEXT_REPO = "KernelSU-Next/KernelSU-Next"
KSUNEXT_BRANCH = "dev"
MANAGER_WORKFLOW = "build-manager-ci.yml"
MANAGER_ARTIFACT = "manager"


def _gh(*args: str) -> str:
    res = subprocess.run(["gh", *args], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed: {res.stderr.strip()}")
    return res.stdout


def find_manager_run() -> tuple[int, str]:
    """Return the id and commit of the newest dev push build that still has its manager APK."""
    # Only push builds upload the APK, and only they are signed with the key the driver expects.
    query = f"branch={KSUNEXT_BRANCH}&event=push&status=success&per_page=10"
    runs = json.loads(_gh("api", f"repos/{KSUNEXT_REPO}/actions/workflows/{MANAGER_WORKFLOW}/runs?{query}"))
    for run in runs["workflow_runs"]:
        artifacts = json.loads(
            _gh("api", f"repos/{KSUNEXT_REPO}/actions/runs/{run['id']}/artifacts?name={MANAGER_ARTIFACT}")
        )
        if any(not artifact["expired"] for artifact in artifacts["artifacts"]):
            return run["id"], run["head_sha"]
    raise ValueError(f"No {KSUNEXT_REPO} {KSUNEXT_BRANCH} build with an unexpired {MANAGER_ARTIFACT} artifact")


def download_manager(run_id: int, output_dir: Path) -> Path:
    with tempfile.TemporaryDirectory() as tmpdir:
        _gh("run", "download", str(run_id), "-R", KSUNEXT_REPO, "-n", MANAGER_ARTIFACT, "-D", tmpdir)
        apks = sorted(Path(tmpdir).rglob("*.apk"))
        if len(apks) != 1:
            raise RuntimeError(f"Expected one APK in run {run_id}, found {len(apks)}")
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / apks[0].name
        shutil.copyfile(apks[0], target)
    return target


def fetch_manager(output_dir: Path) -> tuple[str, Path]:
    run_id, commit = find_manager_run()
    apk = download_manager(run_id, output_dir)
    print(f"manager_run={run_id} manager_commit={commit} manager_apk={apk.name}")

    github_env = os.environ.get("GITHUB_ENV")
    if github_env and Path(github_env).is_file():
        with open(github_env, "a") as env_file:
            env_file.write(f"MANAGER_RUN={run_id}\n")
            env_file.write(f"MANAGER_COMMIT={commit}\n")
            env_file.write(f"MANAGER_APK={apk.name}\n")

    return commit, apk


def main() -> None:
    parser = argparse.ArgumentParser(description="Download the KernelSU-Next dev manager APK and report its commit.")
    parser.add_argument("--output-dir", type=Path, default=Path("dist"), help="Where to put the APK (default: dist)")
    args = parser.parse_args()

    try:
        fetch_manager(args.output_dir)
    except Exception as exc:
        print(f"::error::{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
