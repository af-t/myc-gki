import tempfile
import unittest
from pathlib import Path

from scripts.fix_vendor_page_refcount import HOOKS, NEW, fix_vendor_page_refcount

RECLAIM_SITE = (
    "\ttrace_android_vh_alloc_pages_reclaim_bypass(gfp_mask, order,\n"
    "\t\talloc_flags, ac->migratetype, &page);\n"
    "\n"
    "\tif (page)\n"
    "\t\tgoto got_pg;\n"
    "\n"
    "\tif (direct_reclaim_retries < ULONG_MAX)\n"
    "\t\tdirect_reclaim_retries++;\n"
)

FAILURE_SITE = (
    "fail:\n"
    "\ttrace_android_vh_alloc_pages_failure_bypass(gfp_mask, order,\n"
    "\t\talloc_flags, ac->migratetype, &page);\n"
    "\tif (page)\n"
    "\t\tgoto got_pg;\n"
    "\n"
    "\twarn_alloc(gfp_mask, ac->nodemask,\n"
)

HOOK_SITE = RECLAIM_SITE + FAILURE_SITE

HOOK_NEW = (
    "inline void post_alloc_hook(struct page *page, unsigned int order,\n"
    "\t\t\t\tgfp_t gfp_flags)\n"
    "{\n"
    "\tset_page_private(page, 0);\n"
    "\tarch_alloc_page(page, order);\n"
    "}\n"
    "\n"
    "void prep_new_page(struct page *page, unsigned int order, gfp_t gfp_flags,\n"
    "\t\t\t\t\t\t\tunsigned int alloc_flags)\n"
    "{\n"
    "\tpost_alloc_hook(page, order, gfp_flags);\n"
    "\tset_page_refcounted(page);\n"
    "}\n"
)

HOOK_OLD = (
    "inline void post_alloc_hook(struct page *page, unsigned int order,\n"
    "\t\t\t\tgfp_t gfp_flags)\n"
    "{\n"
    "\tset_page_private(page, 0);\n"
    "\tset_page_refcounted(page);\n"
    "\tarch_alloc_page(page, order);\n"
    "}\n"
)


def write_tree(base: Path, body: str) -> Path:
    target = base / "mm" / "page_alloc.c"
    target.parent.mkdir(parents=True)
    target.write_text(body)
    return target


class TestFixVendorPageRefcount(unittest.TestCase):
    def test_patches_when_post_alloc_hook_leaves_refcount(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            target = write_tree(base, HOOK_NEW + "\n" + HOOK_SITE)

            self.assertEqual(fix_vendor_page_refcount(base), "patched")

            content = target.read_text()
            for hook in HOOKS:
                self.assertEqual(content.count(NEW.format(hook=hook)), 1)
            self.assertNotIn("\tif (page)\n\t\tgoto got_pg;\n", content)
            self.assertEqual(content.count("set_page_refcounted(page);"), 1 + len(HOOKS))

    def test_skips_when_post_alloc_hook_sets_refcount(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            body = HOOK_OLD + "\n" + HOOK_SITE
            target = write_tree(base, body)

            self.assertEqual(fix_vendor_page_refcount(base), "not needed")
            self.assertEqual(target.read_text(), body)

    def test_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            target = write_tree(base, HOOK_NEW + "\n" + HOOK_SITE)

            fix_vendor_page_refcount(base)
            once = target.read_text()

            self.assertEqual(fix_vendor_page_refcount(base), "already patched")
            self.assertEqual(target.read_text(), once)

    def test_missing_hook_fails(self):
        for site in ("", RECLAIM_SITE, FAILURE_SITE):
            with self.subTest(site=site), tempfile.TemporaryDirectory() as tmpdir:
                base = Path(tmpdir)
                body = HOOK_NEW + "\n" + site
                target = write_tree(base, body)

                with self.assertRaises(ValueError):
                    fix_vendor_page_refcount(base)
                self.assertEqual(target.read_text(), body)

    def test_unexpected_code_after_hook_fails(self):
        for good, other in ((RECLAIM_SITE, FAILURE_SITE), (FAILURE_SITE, RECLAIM_SITE)):
            with self.subTest(site=good), tempfile.TemporaryDirectory() as tmpdir:
                base = Path(tmpdir)
                bad = good.replace("\tif (page)\n", "\tfoo();\n\tif (page)\n")
                self.assertNotEqual(bad, good)
                write_tree(base, HOOK_NEW + "\n" + bad + other)

                with self.assertRaises(ValueError):
                    fix_vendor_page_refcount(base)

    def test_missing_target_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(FileNotFoundError):
                fix_vendor_page_refcount(Path(tmpdir))


if __name__ == "__main__":
    unittest.main()
