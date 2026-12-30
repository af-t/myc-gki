# myc-gki - My Custom GKI

Automated CI build workflows and modular integration scripts for personal Android Generic Kernel Image (GKI) 6.12 (android16) builds.

## Credits

This project integrates, adapts, and ports patches and techniques from the following authors and open-source repositories:

- **Android Common Kernel (ACK)** - [Google / AOSP](https://android.googlesource.com/kernel/common)
  Base Android Generic Kernel Image (GKI) tree and Kleaf build infrastructure.
- **BORE (Burst-Oriented Response Enhancer) CPU Scheduler** - [Masahito Suzuki (@firelzrd)](https://github.com/firelzrd/bore-scheduler)
  Burst-oriented interactive CPU scheduler algorithmic extension adapted for KMI preservation.
- **NoMount** - [maxsteeel (@maxsteeel)](https://github.com/maxsteeel/nomount)
  In-kernel VFS path redirection framework.
- **FMRD (Fix My Root Detection)** - [af-t](https://github.com/af-t/fmrd)
  Kernel-level VFS and syscall anti-detection patch closing `/data/adb` probes, devpts root PTY ownership leaks, task visibility checks, and FUSE zero-width character lookups.
- **SUSFS (KernelSU root hiding)** - [simonpunk (@simonpunk)](https://gitlab.com/simonpunk/susfs4ksu)
  Kernel-level isolation and root evasion patches.
- **KernelSU** - [tiann (@tiann)](https://github.com/tiann/KernelSU)
  Kernel-based root solution for Android GKI devices.
- **KowSU** - [KOWX712 (@KOWX712)](https://github.com/KOWX712/KernelSU)
  KernelSU fork based on backslashxx, focused on Material theming; no SUSFS integration.
- **KernelSU-Next** - [rifsxd (@rifsxd)](https://github.com/rifsxd/KernelSU-Next)
  Active KernelSU continuation with extended patch support.
- **SukiSU-Ultra** - [The-SukiSU-Ultra-Project](https://github.com/The-SukiSU-Ultra-Project/SukiSU-Ultra)
  KernelSU-based root flavor for GKI kernels.
- **BakaSU** - [Baka-SU](https://github.com/Baka-SU/BakaSU)
  KernelSU-based root solution for Android GKI (formerly ReSukiSU).
- **Wild-style / Kernel Bypass Techniques**
  Implementation techniques for module symbol CRC mismatch bypass and removing protected symbol restrictions.

## Targets

Each SPL in `.github/config/android16-6.12.json` is one build target with its own pinned `kernel/common` tag:

| SPL | Common tag | Kernel | KMI generation |
|---|---|---|---|
| `2025-09` | `android16-6.12-2025-09_r40` | 6.12.38 | 5 |
| `2025-12` | `android16-6.12-2025-12_r53` | 6.12.58 | 6 |
| `2026-09` | `android16-6.12-2026-09_r24` | 6.12.92 | 6 |

Vendor modules only load on a kernel of the same KMI generation, so pick the SPL whose generation matches the firmware.

Pieces that depend on the source are pinned per sublevel and selected with `--sublevel` (the workflow passes `matrix.sublevel`; scripts fall back to `SUBLEVEL` in the kernel `Makefile`):

| Piece | 6.12.38 | 6.12.58 | 6.12.92 |
|---|---|---|---|
| BORE patch | `patches/bore-6.12.38.patch` (task_struct KABI slots 3-7) | `patches/bore-6.12.58.patch` (slots 4-8, ported from the 6.12.92 patch) | `patches/bore-6.12.92.patch` (slots 4-8, slot 3 is used by ACK; reworked for `__pick_eevdf(cfs_rq, protect)`) |
| FMRD patch | `patches/fmrd-6.12.patch` | `patches/fmrd-6.12.patch` | `patches/fmrd-6.12.patch` |
| FMRD patch with SUSFS | `patches/fmrd-6.12.38-susfs.patch` | not supported | `patches/fmrd-6.12.92-susfs.patch` |
| susfs4ksu (`gki-android16-6.12`) | `acb92d4` (last commit before the branch was rebased onto 6.12.92) | not supported | `31aa0111` |
| KernelSU with SUSFS | `0a1f3ff` | not supported | `6f02d301` |

## Vendor Fixes

`scripts/fix_vendor_page_refcount.py` runs on every target. Since 6.12.78 (upstream `8fd10a892a8d`), `post_alloc_hook()` no longer sets the page refcount. Vendor modules that call it through an address found at runtime (for example Transsion `priority_allocate`, from its `android_vh_alloc_pages_reclaim_bypass` handler) then hand out pages with refcount 0, which are freed while still in use (`Bad page state`, RCU stalls). The script sets the refcount of such pages where the hook returns them. It changes nothing when `post_alloc_hook()` still sets the refcount (6.12.38, 6.12.58).

## KernelSU-Next Dev

`root_flavor=ksunext` builds the latest KernelSU-Next release. `root_flavor=ksunext-dev` builds its `dev` branch and puts the manager APK next to `Image` in the artifact.

`scripts/fetch_ksunext_manager.py` takes both from one place: the newest successful push run of the KernelSU-Next `Build Manager CI` workflow on `dev`. The driver is checked out at that run's commit, so driver and manager always have the same version. The run is recorded as `manager_run` in `BuildInfo.txt`.

The download uses the workflow's own `GITHUB_TOKEN`. If GitHub refuses it for another repository, add a personal access token that can read public repositories as the `KSUN_ARTIFACT_TOKEN` secret.

## Feature Combinations

| Combination | Status | Reason |
|---|---|---|
| `with_susfs=true` with `root_flavor=ksu` | Supported | KernelSU is pinned to the commit the pinned susfs4ksu revision syncs its KernelSU patch with |
| `with_susfs=true` with `root_flavor=bakasu` | Supported | BakaSU exposes the same `CONFIG_KSU_SUSFS_*` Kconfig as susfs4ksu |
| `with_susfs=true` with `root_flavor=ksunext` or `ksunext-dev` | Rejected | KernelSU-Next ships its own SUSFS integration, not synced with the susfs4ksu commits pinned here |
| `with_susfs=true` with `root_flavor=sukisu-ultra` | Rejected | Its `builtin` branch needs a pre-6.12 `security_add_hooks` signature, which no android16-6.12 sublevel has |
| `with_susfs=true` with `root_flavor=kowsu` | Rejected | No SUSFS integration upstream |
| `with_susfs=true` with `with_fmrd=true` | Supported | The matching `patches/fmrd-6.12.<sublevel>-susfs.patch` is applied automatically when SUSFS is present |

Rejected combinations fail fast in `scripts/setup_root.py` with an explicit error instead of a cryptic patch failure.

## DWYOR

This repository and its resulting kernel builds are personal experimental projects provided as-is. Flashing custom kernels involves inherent risks including bootloops, data loss, or bricked devices. Always keep a verified backup of your stock boot images (`boot`, `init_boot`, `vbmeta`) and ensure your bootloader recovery paths are accessible before flashing. Do with your own risk.
