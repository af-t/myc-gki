import argparse
import re
import sys
from pathlib import Path

HOOK = "trace_android_vh_alloc_pages_reclaim_bypass("
OLD = "\tif (page)\n\t\tgoto got_pg;\n"
NEW = (
    "\tif (page) {\n"
    "\t\tif (unlikely(!page_ref_count(page)))\n"
    "\t\t\tset_page_refcounted(page);\n"
    "\t\tgoto got_pg;\n"
    "\t}\n"
)
MAX_GAP = 200


def post_alloc_hook_sets_refcount(text: str) -> bool:
    match = re.search(
        r"^(?:inline )?void post_alloc_hook\([^)]*\)\s*\{(.*?)^\}",
        text,
        re.S | re.M,
    )
    if not match:
        raise ValueError("post_alloc_hook() definition not found")
    return "set_page_refcounted(page);" in match.group(1)


def fix_vendor_page_refcount(kernel_dir: Path) -> str:
    target = kernel_dir / "mm" / "page_alloc.c"
    if not target.is_file():
        raise FileNotFoundError(f"{target} not found")

    text = target.read_text()
    hook = text.find(HOOK)
    if hook < 0:
        raise ValueError(f"{HOOK} call not found in {target}")
    end = text.find(";", hook)
    if end < 0:
        raise ValueError(f"unterminated {HOOK} call in {target}")

    tail = text[end + 1:end + 1 + MAX_GAP + len(NEW)]
    if NEW in tail:
        return "already patched"
    if post_alloc_hook_sets_refcount(text):
        return "not needed"

    pos = text.find(OLD, end)
    if pos < 0 or pos - end > MAX_GAP or text[end + 1:pos].strip():
        raise ValueError(f"'if (page) goto got_pg;' not found after {HOOK} in {target}")

    target.write_text(text[:pos] + NEW + text[pos + len(OLD):])
    return "patched"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Set the refcount of pages returned by the alloc_pages_reclaim_bypass vendor hook."
    )
    parser.add_argument(
        "--kernel-dir",
        type=Path,
        default=Path("kernel/common"),
        help="Path to kernel common tree (default: kernel/common)",
    )
    args = parser.parse_args()

    try:
        result = fix_vendor_page_refcount(args.kernel_dir)
        print(f"Vendor page refcount fix: {result}")
    except Exception as exc:
        print(f"::error::{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
