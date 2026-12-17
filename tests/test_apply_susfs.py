import tempfile
import unittest
from pathlib import Path

from scripts.apply_susfs import (
    SUSFS_COMMITS,
    apply_susfs_defconfig,
    patch_selinux_hide,
    patch_task_mmu,
    susfs_commit_for,
)
from scripts.setup_root import KSU_SUSFS_COMMITS


class TestApplySusfs(unittest.TestCase):
    def test_apply_susfs_defconfig(self):
        with tempfile.NamedTemporaryFile("w+", delete=False) as f:
            f.write("CONFIG_EXISTING=y\n")
            f.flush()
            defconfig = Path(f.name)
            apply_susfs_defconfig(defconfig)
            content = defconfig.read_text().splitlines()
            self.assertIn("CONFIG_KSU_SUSFS=y", content)
            self.assertIn("CONFIG_KSU_SUSFS_OPEN_REDIRECT=y", content)

    def test_susfs_commit_for(self):
        self.assertEqual(susfs_commit_for("38"), "acb92d4abc922cac384a207744b2db40281a7c7f")
        self.assertEqual(susfs_commit_for("92"), "31aa0111a7ec3e6eaf7f02a9bf6fdb9a88b65c19")
        with self.assertRaises(ValueError):
            susfs_commit_for("58")

    def test_susfs_and_ksu_pins_cover_same_sublevels(self):
        self.assertEqual(sorted(SUSFS_COMMITS), sorted(KSU_SUSFS_COMMITS))

    def test_patch_task_mmu(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            proc = base / "fs" / "proc"
            proc.mkdir(parents=True)
            target = proc / "task_mmu.c"
            target.write_text("static void foo() { VMA_PAD_START(vma); }\n")
            patch_task_mmu(base)
            content = target.read_text()
            self.assertIn("#define VMA_PAD_START(vma)", content)

    def test_patch_selinux_hide(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            target = base / "security" / "selinux_hide.c"
            target.parent.mkdir(parents=True)
            target.write_text("extern void security_dump_masked_av_fn();\nif (security_dump_masked_av_fn) {}\n")
            patch_selinux_hide(base)
            content = target.read_text()
            self.assertIn("&security_dump_masked_av_fn", content)


if __name__ == "__main__":
    unittest.main()
