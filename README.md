# Lumix G81 — 29:59 Recording Limit Research (`[REDACTED]`)

> [!WARNING]
> **Status: `[REDACTED]` — Persistent CFW Workflow Currently Not Functional Out of the Box**
>
> Essential parts of this repository — specifically the **firmware signature-check circumvention script**, **automated custom firmware (CFW) builder**, **container re-encoder**, and **bypass-verification harness** — have been **redacted for legal reasons**.
>
> Because critical components are intentionally missing, **the persistent CFW workflow in this repository currently does not work out of the box**. Nothing was silently removed: every omitted script, offset, and instruction is explicitly marked as `[REDACTED]` for full transparency.

An independent reverse-engineering project documenting how the legacy European
**29:59 video recording limit** (an obsolete EU video-tariff timer) works on the
**Panasonic Lumix DMC-G81** (EU model, firmware V1.60).

---

## Live-Verified Proof

The unlock was **live-verified** on my own EU Lumix DMC-G81 — showing custom
firmware (`HolmeBengtCFW Ver.1.6`) in the camera menu, a live recording timer
of **`R41m27s`** (above the 29:59 cap), a battery-out persistence test, and a
continuous recording past 30 minutes:

> 📹 **Reddit Discussion & Proof Post:**
> **[First ever custom firmware for the G81 removes the 30-min recording limit — r/Lumix](https://www.reddit.com/r/Lumix/comments/1yf4mq9/first_ever_custom_firmwear_for_the_g81_removes/)**
>
> 🌐 **Project Showcase:** https://cfw.holmebengt.com

### Video Demo (Firmware Screen & `R41m27s` Recording Timer)

| `HolmeBengtCFW Ver.1.6` in the camera menu | Live recording timer `R41m27s` |
|---|---|
| <img src="media/proof-cfw-version.jpg" width="380" alt="Firmware display showing HolmeBengtCFW Ver.1.6"> | <img src="media/proof-timer.jpg" width="380" alt="Live view showing recording timer R41m27s"> |

▶ **[Watch the 16-second proof clip](https://github.com/HBHManagement/lumix-g81-recording-limit-hack/releases/download/v1.0-cfw-proof/g81-proof.mp4)** — 1080×1920, H.264, no audio, 6.8 MB. Camera menu → firmware screen → continuous recording with the timer running past 30 minutes, then a battery-out persistence check.

<!-- Inline player: GitHub strips <video> tags from READMEs, so the clip is served as a release asset.
     A real inline player would need a github.com/user-attachments URL (drag & drop in the web editor). -->

---

## Two Paths: Volatile (RAM) vs. Persistent (CFW)

| Path | What | Persistent? | Flash Risk? | Status in This Repo |
|---|---|---|---|---|
| **Volatile RAM unlock** | Set `0x01f74dac: 0 → 1` via USB service mode | No (reverts on power-off) | **None** (zero flash) | ✅ Documented & included |
| **Persistent CFW** | Patch firmware + unsigned SD update | **Yes** (survives battery-out) | Medium | 🟥 **`[REDACTED]` — does not work out of the box** |

- **Non-destructive volatile path:** [`docs/VOLATILE-RAM-UNLOCK.md`](docs/VOLATILE-RAM-UNLOCK.md) leaves the camera's flash memory and firmware signatures completely untouched and resets automatically on power-off.
- **Persistent CFW path:** Conceptually documented for educational and transparency purposes only; all circumvention, signature-bypass, and CFW-packaging scripts have been redacted for legal reasons.

---

## Persistent CFW Overview (Partially `[REDACTED]`)

The original 5-step research pipeline tested on my own camera was:

```mermaid
flowchart LR
    A["1. Download & Inspect<br/>Official Firmware"] --> B["2. AES Key Research<br/>Method Only"]
    B --> C["3. Build & Verify CFW<br/>[REDACTED]"]
    C --> D["4. RAM Signature Bypass<br/>[REDACTED]"]
    D --> E["5. SD Update<br/>[REDACTED]"]
```

| Step | What | Status |
|---|---|---|
| **1** | Download & inspect the official firmware from Panasonic (read-only) | ✅ Included |
| **2** | High-level AES-128 key-recovery methodology (no keys included) | ⚠️ Method only (offsets `[REDACTED]`) |
| **3** | Build patched CFW & run emulator bypass verification | 🟥 **`[REDACTED]`** (legal reasons) |
| **4** | Bypass firmware signature verification in RAM | 🟥 **`[REDACTED]`** (legal reasons) |
| **5** | Flash unsigned CFW via SD update | 🟥 **`[REDACTED]`** (not functional without Steps 3–4) |

---

## What This Repo Contains

- **Architectural & reverse-engineering documentation** — how the UPD container format, reduced-round AES-128-CBC encryption, and the `is_eu_limit_active()` double-gate limit work.
- **Read-only inspection & analysis scripts** — standalone Python tools for inspecting official UPD containers, reading RAM via USB service mode, and searching offline dumps for time-limit constants.
- **Non-destructive volatile RAM unlock** — [`tools/g81_ram_unlock.py`](tools/g81_ram_unlock.py) (zero flash writes, no signature bypass).
- **Transparent `[REDACTED]` stubs** — files removed for legal reasons remain visible in `tools/` as explicit `[REDACTED]` placeholders rather than disappearing silently.

## What This Repo Does NOT Contain

> [!IMPORTANT]
> - **No circumvention scripts, signature-bypass tools, or bypass addresses** — `[REDACTED]` for legal reasons.
> - **No automated CFW builder, re-encoder, or flashable firmware images** — `[REDACTED]` for legal reasons.
> - **No AES keys or decryption keys** — never published or distributed here.
> - **No Panasonic firmware binaries** — download official updates directly from Panasonic.
> - **No RAM dumps** — device-specific and may contain serial numbers.

---

## The Research in 30 Seconds

1. **The limit** is enforced by an EU check function `is_eu_limit_active()` at `VA 0x800bf4a0` in the `program` section, gated by both a hardware-strap RAM flag (`0x01f74dac`) and an EU region flag (`0x00040426`).
2. **Volatile RAM unlock (non-destructive):** Setting the volatile runtime flag `0x01f74dac` (`0 → 1`) via USB service mode lifts the 29:59 cap until the camera is powered off — without touching flash or firmware signatures.
3. **Firmware encryption:** Modules in Panasonic's UPD container use AES-128-CBC with a reduced round count (5 rounds for most modules, 4 for `avchd_info`). No keys are shipped in this repo.
4. **Persistent patch (concept):** Returning `0` unconditionally from `is_eu_limit_active()` lifts the EU timer at the firmware level.
5. **CFW packaging & signature verification bypass:** **`[REDACTED]`** — the circumvention scripts, offsets, and actionable steps used to package unsigned firmware and bypass ECDSA signature verification on my own camera have been removed for legal reasons.

---

## Documentation

| Document | Status | What it covers |
|---|---|---|
| **[docs/VOLATILE-RAM-UNLOCK.md](docs/VOLATILE-RAM-UNLOCK.md)** | ✅ Intact | Non-destructive, zero-flash volatile RAM unlock (reverts on power-off). |
| [docs/REVERSE-ENGINEERING-G81.md](docs/REVERSE-ENGINEERING-G81.md) | ⚠️ Partially `[REDACTED]` | Technical writeup: UPD format, reduced-round AES, double-gate limit analysis; bypass & key offsets redacted. |
| [docs/COMPLETE-GUIDE.md](docs/COMPLETE-GUIDE.md) | ⚠️ Partially `[REDACTED]` | End-to-end research overview; Steps 3–5 (CFW build, signature bypass, flashing) redacted — does not work out of the box. |
| [docs/SAFE-FLASH-PROTOCOL.md](docs/SAFE-FLASH-PROTOCOL.md) | ⚠️ Partially `[REDACTED]` | Historical pre-flash safety checklist from live testing; CFW/bypass phases redacted. |

---

## Tools

| Tool | Purpose | Status |
|---|---|---|
| `lumix_upd.py` | Inspect official UPD firmware containers (read-only) | ✅ Included |
| `g81_codec.py` | Educational pure-Python reduced-round AES-128-CBC codec (key-free) | ✅ Included |
| `g81_decode.py` | Local module inspection/decoder (key-free, read-only) | ✅ Included |
| **`g81_build_cfw.py`** | Custom firmware builder & patcher | 🟥 **`[REDACTED]`** (legal reasons) |
| **`g81_reencode.py`** | UPD container module re-encoder | 🟥 **`[REDACTED]`** (legal reasons) |
| **`emu_g81_verify.py`** | Unicorn updater & signature-gate bypass verifier | 🟥 **`[REDACTED]`** (legal reasons) |
| **`g81_sigbypass.py`** | RAM ECDSA signature-check circumvention script | 🟥 **`[REDACTED]`** (legal reasons) |
| `g81_usb_probe.py` | Check USB service-mode descriptors (read-only) | ✅ Included |
| `g81_service_read.py` | Read RAM via USB service mode (read-only) | ✅ Included |
| `g81_vollsnap.py` | Read-only 1 KiB RAM block snapshot (4 safe blocks default) | ✅ Included |
| `g81_usb_reset.py` | Soft USB reset + liveness re-check if a session stalls | ✅ Included |
| `g81_ram_unlock.py` | Volatile RAM unlock (`0x01f74dac`, zero-flash, no sig bypass) | ✅ Included |
| `g81_write_probe.py` | Reversible single-halfword diagnostic RAM probe | ✅ Included |
| `limit_hunt.py` | Search offline dumps for time-limit constants (read-only) | ✅ Included |
| `const_scan.py` | Offline constant scanner (read-only) | ✅ Included |
| `time_constants.py` | Offline time-constant pattern scan (read-only) | ✅ Included |
| `xref_region.py` / `xref_region2.py` | Offline cross-reference analysis (read-only) | ✅ Included |

The USB tools require PyUSB and libusb-package. The dump scan scripts accept
a binary dump as a positional argument. Install NumPy for `time_constants.py`
and both `xref_region` scripts, and Capstone for the two `xref_region` scripts.

---

## Safety, Legal & Liability

> [!CAUTION]
> - **Educational & interoperability research only.** Everything is strictly at your own risk, only on hardware you own.
> - **Why parts are `[REDACTED]`:** To avoid distributing technological-protection circumvention scripts (ECDSA signature bypass) or unsigned firmware builders, those components have been intentionally redacted. As a result, the persistent CFW workflow is **not functional out of the box**.
> - This repository hosts **no circumvention scripts**, **no Panasonic firmware binaries**, **no custom firmware images**, **no RAM dumps**, and **no encryption keys**.
> - No warranty, no liability. The MIT license applies solely to the original code in this repository, not to Panasonic firmware.

---

## Acknowledgements

The USB service mode protocol and reduced-round AES structure were documented by community-driven Lumix firmware research (including the open, MIT-licensed `s5-unlocker` project). Thanks to everyone who has shared their technical findings.

## License

MIT — see [LICENSE](LICENSE).
