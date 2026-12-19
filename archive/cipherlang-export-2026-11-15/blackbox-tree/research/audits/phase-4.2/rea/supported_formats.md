# Supported Formats (Phase 4.2 — evidence-based only)

Claimed only where proven by REA's tests or NEXUS docs **and** a local rerun. No format is claimed before its artifact is tested in Blackbox.

| Format | REA unit | Verified here? | MVP status |
|--------|----------|----------------|------------|
| Text/source (py/sh/… ) | `file_detector` magic+ext | ✓ 8/8 detector tests pass locally | **GO (detection only)** |
| ELF | `binary_analyzer` (hdr path w/o lief) | partial — tested with dummy 64B header (test asserts `elf or unknown`) | **DETECT + header, symbols best-effort** |
| PE/SO/DLL | `binary_analyzer` (+lief/pefile) | NOT locally (deps absent) | **DETECT; deep NOT_SUPPORTED here** |
| APK/DEX | `apk_analyzer` (+androguard) | NOT locally (deps absent) | **DETECT (magic); deep NOT_SUPPORTED** |
| ZIP/JAR | magic `PK\x03\x04` | ✓ (zip test) | **LIST members; no unpack** |
| Strings | `binary_analyzer` strings | ✓ (code path stdlib) | **GO** |
| SHA-256 | `evidence_collector` + detector | ✓ (test sha256) | **GO** |

**Rule honoured:** strings extraction is NOT program analysis; APK listing is NOT behaviour understanding (runtime). No behavioural claims made.
