import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

FMRD_VERSION = "1.0.0"
FMRD_OPTS = [
    "CONFIG_FMRD=y",
]

# SUSFS rewrites the fs/namei.c regions FMRD hooks into, so the patch needs a
# SUSFS-specific variant that anchors on the patched source layout. The pinned
# susfs4ksu commit differs per sublevel, so the SUSFS variant does too.
SUSFS_MARKER = "include/linux/susfs.h"
PATCH_NAMES = {
    "base": {
        "38": "fmrd-6.12.patch",
        "58": "fmrd-6.12.patch",
        "92": "fmrd-6.12.patch",
    },
    "susfs": {
        "38": "fmrd-6.12.38-susfs.patch",
        "92": "fmrd-6.12.92-susfs.patch",
    },
}


def apply_fmrd_defconfig(defconfig_path: Path) -> None:
    lines = defconfig_path.read_text().splitlines(keepends=True)
    key_to_line = {}
    for i, line in enumerate(lines):
        if line.startswith("CONFIG_") and "=" in line:
            key = line.split("=", 1)[0]
            key_to_line[key] = i
        elif line.startswith("# CONFIG_") and line.strip().endswith(" is not set"):
            key = line.strip().split()[1]
            key_to_line[key] = i

    for opt in FMRD_OPTS:
        key = opt.split("=", 1)[0]
        if key in key_to_line:
            lines[key_to_line[key]] = f"{opt}\n"
        else:
            lines.append(f"{opt}\n")

    defconfig_path.write_text("".join(lines))


def find_common_dir(kernel_dir: Path) -> Path:
    if (kernel_dir / "common" / "include" / "linux").is_dir():
        return kernel_dir / "common"
    if (kernel_dir / "include" / "linux").is_dir():
        return kernel_dir
    raise FileNotFoundError(f"Cannot find kernel common directory under {kernel_dir}")


def detect_variant(common_dir: Path) -> str:
    if (common_dir / SUSFS_MARKER).is_file():
        return "susfs"
    return "base"


def detect_sublevel(common_dir: Path) -> str:
    makefile = common_dir / "Makefile"
    if makefile.is_file():
        for line in makefile.read_text().splitlines()[:10]:
            match = re.fullmatch(r"SUBLEVEL\s*=\s*(\d+)\s*", line)
            if match:
                return match.group(1)
    raise ValueError(f"Cannot read SUBLEVEL from {makefile}")


def resolve_patch_file(patch_arg: Path | None, variant: str = "base", sublevel: str | None = None) -> Path:
    if patch_arg is not None:
        if not patch_arg.is_file():
            raise FileNotFoundError(f"FMRD patch file not found: {patch_arg}")
        return patch_arg.resolve()

    names = PATCH_NAMES[variant]
    if sublevel not in names:
        raise ValueError(f"No FMRD {variant} patch for sublevel {sublevel}; supported: {', '.join(sorted(names))}")
    name = names[sublevel]
    script_root = Path(__file__).resolve().parent.parent
    default_patch = script_root / "patches" / name
    if default_patch.is_file():
        return default_patch

    cwd_patch = Path.cwd() / "patches" / name
    if cwd_patch.is_file():
        return cwd_patch.resolve()

    raise FileNotFoundError(f"Default FMRD patch not found at {default_patch} or {cwd_patch}")


def wire_fmrd(common_dir: Path) -> None:
    fs_dir = common_dir / "fs"
    if not fs_dir.is_dir():
        return

    makefile = fs_dir / "Makefile"
    if makefile.is_file():
        make_content = makefile.read_text()
        if "CONFIG_FMRD" not in make_content:
            makefile.write_text(make_content.rstrip("\n") + "\nobj-$(CONFIG_FMRD) += fmrd.o\n")

    kconfig = fs_dir / "Kconfig"
    if kconfig.is_file():
        kconfig_content = kconfig.read_text()
        if "config FMRD" not in kconfig_content:
            lines = kconfig_content.splitlines(keepends=True)
            last_endmenu = next(
                (i for i in range(len(lines) - 1, -1, -1) if lines[i].strip() == "endmenu"),
                None,
            )
            if last_endmenu is not None:
                fmrd_kconfig_entry = (
                    "config FMRD\n"
                    '\tbool "Fix My Root Detection (FMRD)"\n'
                    "\tdefault y\n"
                    "\thelp\n"
                    "\t  Closes root and app-hiding detection leaks at the VFS and syscall\n"
                    "\t  layer for untrusted callers (UID >= 10000). Blocks /data/adb probing,\n"
                    "\t  spoofs devpts root PTY ownership, prevents task visibility enumeration\n"
                    "\t  via getpriority, and isolates FUSE package lookups with zero-width\n"
                    "\t  characters.\n\n"
                )
                lines.insert(last_endmenu, fmrd_kconfig_entry)
                kconfig.write_text("".join(lines))


def apply_fmrd(
    kernel_dir: Path,
    patch_file: Path | None = None,
    defconfig_path: Path | None = None,
    sublevel: str | None = None,
) -> str:
    common_dir = find_common_dir(kernel_dir)
    variant = detect_variant(common_dir)
    if patch_file is None and sublevel is None:
        sublevel = detect_sublevel(common_dir)
    patch_path = resolve_patch_file(patch_file, variant, sublevel)
    print(f"fmrd_variant={variant} fmrd_patch={patch_path.name}")

    if (common_dir / ".git").is_dir():
        res = subprocess.run(
            ["git", "-C", str(common_dir), "apply", "--check", str(patch_path)],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            subprocess.run(
                ["git", "-C", str(common_dir), "apply", str(patch_path)],
                check=True,
            )
        else:
            with open(patch_path, "rb") as pf:
                subprocess.run(
                    ["patch", "--forward", "-p1", "-d", str(common_dir)],
                    stdin=pf,
                    check=True,
                )
    else:
        with open(patch_path, "rb") as pf:
            subprocess.run(
                ["patch", "--forward", "-p1", "-d", str(common_dir)],
                stdin=pf,
                check=True,
            )

    wire_fmrd(common_dir)

    if defconfig_path is None:
        defconfig_path = common_dir / "arch" / "arm64" / "configs" / "gki_defconfig"

    if defconfig_path.is_file():
        apply_fmrd_defconfig(defconfig_path)

    github_env = os.environ.get("GITHUB_ENV")
    if github_env and Path(github_env).is_file():
        with open(github_env, "a") as env_file:
            env_file.write(f"FMRD_VERSION={FMRD_VERSION}\n")

    return FMRD_VERSION


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply FMRD (Fix My Root Detection) patch and configuration.")
    parser.add_argument(
        "--kernel-dir",
        type=Path,
        default=Path("kernel"),
        help="Path to kernel directory (containing common/ or being common/)",
    )
    parser.add_argument(
        "--patch-file",
        type=Path,
        default=None,
        help="Path to an FMRD patch (default: picked by variant and sublevel from patches/)",
    )
    parser.add_argument(
        "--defconfig",
        type=Path,
        default=None,
        help="Optional explicit path to gki_defconfig",
    )
    parser.add_argument(
        "--sublevel",
        type=str,
        default=None,
        help="Kernel sublevel that selects the patch (default: read from Makefile)",
    )
    args = parser.parse_args()

    try:
        ver = apply_fmrd(args.kernel_dir, args.patch_file, args.defconfig, args.sublevel)
        print(f"FMRD v{ver} applied successfully")
    except Exception as exc:
        print(f"::error::{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
