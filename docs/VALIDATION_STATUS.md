# Verification status — overlay fix

Original failure: the shared flash4m.dtsi overrode flash0 ranges with three cells, but the reported Devicetree parser required four. Removed that override (explicit delete for fixed partitions). Both domains include the same file. The official Feather board definition supplies GPIO13 and USB serial; physical flash and PSRAM sizes are explicitly described in the overlay. The four partition offsets and sizes are unchanged. The build script and CI use the exact Zephyr SHA from the supplied runner log instead of relying on local tag presence.

Checks performed in the authoring sandbox: Bash syntax (including extracted workflow scripts), YAML parse, Python syntax, flash partition arithmetic and shared-overlay checks, archive integrity. No signing key is bundled.

Not performed: full Zephyr preprocessing / Kconfig / CMake / compile / link, signing, real runner cache hit, flashing, BLE OTA, rollback or hardware fault injection. The sandbox has no west, Zephyr SDK or Docker runtime and cannot download them. Build and hardware validation must be completed on the existing worker and Feather before release.
