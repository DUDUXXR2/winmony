# Architecture and optimization notes

Winmony targets Windows x86-64 and user-supplied ARM64 HarmonyOS firmware. Verified milestones and open issues are persisted in the local workflow journal; a Linux guest is not equivalent to HarmonyOS.

## References and boundaries
- Droidmony: https://github.com/NarYuki/Droidmony — ARM64 userland runtime, Linux syscall/IPC compatibility and device brokers; AGPL-3.0. It assumes an Android host/GPU. Winmony has verified the unmodified standalone msh loader with an independent ELF in an isolated QEMU guest.
- iDroid: https://github.com/tiann/iDroid/blob/main/docs/architecture.md — modular guest process/runtime, shared memory state and descriptor ownership; per-system data, host Linux option, no CPU translation on ARM hosts. Reference ideas only; GPL-3.0 code not incorporated into this independent desktop source.
- iDroid graphics: https://github.com/tiann/iDroid/blob/main/gpu/README.md — GPU-host/guest separation, Vulkan backend, shared frame buffers. Its iOS Metal driver is not applicable to HarmonyOS; adapt the architecture, not its guest-specific code.
- WineHua: https://github.com/winehua/WineHua — separate graphics, audio, and input brokers, VirGL/Venus/Wayland, opposite direction of instruction translation. LGPL-2.1; reference design only.
- QEMU TCG: x86-64 to AArch64 execution already verified. ARM64 hosts may avoid TCG where compatible; never assume this for x86 hosts.

## Performance requirements
Prepare one immutable, verified firmware-image set per model/version/hash, preserve the original OTA, and reuse the prepared data on next launch. Keep mobile/PC instance data and writable overlays separate; mobile remains untested. Use measured stage timings and explicit progress rather than invented estimated completion. Root filesystem mapping should remain read-only until a separately identified runtime data overlay is introduced. Explore native host graphics with isolated command transport and bounded frame queues; avoid extra frame copies wherever actual supported APIs permit. Preserve guest isolation, explicit shared-directory selection, and no host-wide access. Real desktop startup, GPU output, input/audio, and bidirectional sharing require independent acceptance tests.
