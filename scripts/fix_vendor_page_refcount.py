import argparse
import re
import sys
from pathlib import Path

# Vendor hooks in __alloc_pages_slowpath() that can hand back a page of their own.
HOOKS = ("alloc_pages_reclaim_bypass", "alloc_pages_failure_bypass")
OLD = "\tif (page)\n\t\tgoto got_pg;\n"
NEW = (
    "\tif (page) {{\n"
    "\t\tif (unlikely(!page_ref_count(page))) {{\n"
    "\t\t\tpr_warn_once(\"{hook}: vendor page had refcount 0, set to 1\\n\");\n"
    "\t\t\tset_page_refcounted(page);\n"
    "\t\t}}\n"
    "\t\tgoto got_pg;\n"
    "\t}}\n"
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


def patch_hook(text: str, hook: str) -> str:
    call = f"trace_android_vh_{hook}("
    new = NEW.format(hook=hook)

    start = text.find(call)
    if start < 0:
        raise ValueError(f"{call} call not found")
    end = text.find(";", start)
    if end < 0:
        raise ValueError(f"unterminated {call} call")

    if new in text[end + 1:end + 1 + MAX_GAP + len(new)]:
        return text

    pos = text.find(OLD, end)
    if pos < 0 or pos - end > MAX_GAP or text[end + 1:pos].strip():
        raise ValueError(f"'if (page) goto got_pg;' not found after {call}")
    return text[:pos] + new + text[pos + len(OLD):]


def fix_vendor_page_refcount(kernel_dir: Path) -> str:
    target = kernel_dir / "mm" / "page_alloc.c"
    if not target.is_file():
        raise FileNotFoundError(f"{target} not found")

    text = target.read_text()
    if post_alloc_hook_sets_refcount(text):
        return "not needed"

    patched = text
    for hook in HOOKS:
        patched = patch_hook(patched, hook)
    if patched == text:
        return "already patched"

    target.write_text(patched)
    return "patched"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Set the refcount of pages returned by the alloc_pages_*_bypass vendor hooks."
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
