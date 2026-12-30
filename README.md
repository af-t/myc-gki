# myc-gki - My Custom GKI

Automated CI build workflows and modular integration scripts for personal Android Generic Kernel Image (GKI) 6.12 (android16) builds.

## Features

- AOSP GKI without root by default; root and tweaks are chosen per build.
- Root: KernelSU, KowSU, KernelSU-Next (release or `dev`), SukiSU-Ultra, or BakaSU.
- Root hiding: SUSFS and FMRD.
- NoMount VFS path redirection.
- BORE CPU scheduler.
- Vendor module compatibility, on by default: symbol version mismatch bypass, protected export removal, and a page refcount fix.
- Custom kernel branding, sublevel spoofing, LTO mode, and `-O3`.

## Targets

Each SPL in `.github/config/android16-6.12.json` is one build target with its own pinned `kernel/common` tag:

| SPL | Common tag | Kernel | KMI generation |
|---|---|---|---|
| `2025-09` | `android16-6.12-2025-09_r40` | 6.12.38 | 5 |
| `2025-12` | `android16-6.12-2025-12_r53` | 6.12.58 | 6 |
| `2026-09` | `android16-6.12-2026-09_r24` | 6.12.92 | 6 |

Vendor modules only load on a kernel of the same KMI generation, so pick the SPL whose generation matches the firmware.

## Usage

Run the **Build kernel** workflow from the Actions tab, or with the GitHub CLI:

```sh
gh workflow run build.yml -f spl=2025-12 -f root_flavor=ksunext -f with_nomount=true -f with_bore=true
```

Each target uploads an `Image-6.12.<sublevel>-android16-<spl>` artifact with the kernel `Image` and a `BuildInfo.txt` that records the exact sources and options used.

`root_flavor=ksunext-dev` builds the KernelSU-Next `dev` branch and adds the matching manager APK to the artifact. If the APK download is refused, add a personal access token that can read public repositories as the `KSUN_ARTIFACT_TOKEN` secret.

## SUSFS Support

`with_susfs=true` works with `root_flavor=ksu` or `bakasu`, on 6.12.38 and 6.12.92, with or without FMRD. Other combinations stop the build with an error.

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

## DWYOR

This repository and its resulting kernel builds are personal experimental projects provided as-is. Flashing custom kernels involves inherent risks including bootloops, data loss, or bricked devices. Always keep a verified backup of your stock boot images (`boot`, `init_boot`, `vbmeta`) and ensure your bootloader recovery paths are accessible before flashing. Do with your own risk.
