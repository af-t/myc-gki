import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.fetch_ksunext_manager import download_manager, fetch_manager, find_manager_run

RUNS = {"workflow_runs": [{"id": 2, "head_sha": "b" * 40}, {"id": 1, "head_sha": "a" * 40}]}


def fake_gh(artifacts: dict[int, list[bool]], apks: tuple[str, ...] = ("KernelSU_Next.apk",)):
    """Fake gh: artifacts maps a run id to the expired flag of each manager artifact."""

    def run(cmd, **kwargs):
        stdout = ""
        if cmd[1] == "api" and "/workflows/" in cmd[2]:
            stdout = json.dumps(RUNS)
        elif cmd[1] == "api":
            run_id = int(cmd[2].split("/runs/")[1].split("/")[0])
            stdout = json.dumps({"artifacts": [{"expired": flag} for flag in artifacts.get(run_id, [])]})
        else:
            for name in apks:
                (Path(cmd[cmd.index("-D") + 1]) / name).write_text(cmd[3])
        return mock.Mock(returncode=0, stdout=stdout, stderr="")

    return mock.patch("scripts.fetch_ksunext_manager.subprocess.run", side_effect=run)


class TestFetchKsunextManager(unittest.TestCase):
    def test_picks_newest_run(self):
        with fake_gh({2: [False], 1: [False]}):
            self.assertEqual(find_manager_run(), (2, "b" * 40))

    def test_skips_runs_without_usable_artifact(self):
        for newest in ([], [True]):
            with fake_gh({2: newest, 1: [False]}):
                self.assertEqual(find_manager_run(), (1, "a" * 40))

    def test_no_usable_run(self):
        with fake_gh({2: [True]}), self.assertRaises(ValueError):
            find_manager_run()

    def test_gh_failure_is_reported(self):
        failed = mock.Mock(returncode=1, stdout="", stderr="HTTP 403\n")
        with mock.patch("scripts.fetch_ksunext_manager.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
                find_manager_run()

    def test_rejects_unexpected_apk_count(self):
        for apks in ((), ("a.apk", "b.apk")):
            with tempfile.TemporaryDirectory() as tmpdir, fake_gh({}, apks), self.assertRaises(RuntimeError):
                download_manager(2, Path(tmpdir))

    def test_fetch_exports_matching_commit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / "env"
            env_file.touch()
            with fake_gh({2: [False]}), mock.patch.dict(os.environ, {"GITHUB_ENV": str(env_file)}):
                commit, apk = fetch_manager(Path(tmpdir) / "dist")

            self.assertEqual(commit, "b" * 40)
            self.assertEqual(apk.read_text(), "2")
            self.assertEqual(
                env_file.read_text(),
                f"MANAGER_RUN=2\nMANAGER_COMMIT={'b' * 40}\nMANAGER_APK=KernelSU_Next.apk\n",
            )


if __name__ == "__main__":
    unittest.main()
