# Hardware acceptance plan (not yet executed)

Use a lab Feather, USB data cable, serial console, Android nRF Connect Device Manager and a power analyzer. Keep v1, v2, and rollback images signed by the same local key. Save UART logs, MCUmgr response and power traces. Never flash the v2/rollback build directory directly when testing OTA.

| ID | Procedure | Expected |
|---|---|---|
| T01 | Initial west flash v1, power cycle | Bootloader starts, GPIO13 blinks at 500 ms toggle, no boot loop |
| T02 | Scan with nRF Connect; wait at least 30 s | Normal beacon is non-connectable; S3-OTA appears about every 10 s |
| T03 | Observe radio with BLE sniffer / PPK2 | Normal non-scannable TX; connection RX only following connectable events; compare baseline and short bursts |
| T04 | Pair using serial passkey, upload v2, mark TEST, reset | LED toggle 150 ms after boot; self-confirm; image list shows v1.1.0 active and confirmed |
| T05 | Reset after T04 | v2 stays active |
| T06 | Upload rollback image as TEST; reset | Trial logs failure; next boot reverts to v2; v2 stays confirmed |
| T07 | Upload image signed with another key; TEST/reset | Image not executed; confirmed firmware remains available |
| T08 | Stop BLE halfway through upload | Device returns to advertising; same image upload resumes if SMP session state remains, otherwise restarts safely |
| T09 | Power off halfway through upload | Confirmed image boots; restart upload safely |
| T10 | Cut power during swap at randomized points (use relay fixture) | No brick; bootloader recovers valid image |
| T11 | Connect but do not authenticate | Disconnect after 30 s; cooldown 30 s |
| T12 | Authenticate, then stop SMP traffic | Disconnect after 20 s of inactivity |
| T13 | Send SMP continuously | Hard 300 s deadline; reconnect and retry safely |
| T14 | Try to confirm inactive image permanently | Request refused; verify test-only policy on target |
| T15 | Send unsigned image and corrupted signed image | Reject or never boot; old image preserved |
| T16 | Compare USB/pin and battery current on non-connectable baseline | Record additional charge per burst; do not equate 350 ms burst with RX-on time |

Release gates: compile with zero Kconfig warnings; verify actual flash map and image signing; run all tests; add watchdog, production identity provisioning, model/board compatibility, anti-rollback counter, power checks, persistent recovery policy, and HIL campaign before customer deployment. No claim of industrial certification.
