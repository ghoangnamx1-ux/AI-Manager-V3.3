# AI Leader Manager V3.4 (Windows / Linux verified synthetic candidate)

Local browser manager for coordinating Antigravity CLI development workflows. Based on V3.3 commit `682d392b31507277abc240eddd555da9140e2ba5` and its Linux compatibility patch. V3.4 is a separate candidate, not an update of a running V3.3 installation.

## What's new
- Explicit reviewed list of tracked Python unittest, Node or Flutter test files. No implicit discovery or escalation from subset to full. The tests must return a positive test count. Flutter dependency resolution is offline and test uses no-pub.
- Full logs stored locally with revision, candidate commit, scope, selected files and SHA-256 evidence. A local test PASS is not an independent Reviewer PASS.
- Independent Reviewer receives a separate snapshot and explicit test metadata, reports a structured scope/safety/regression/coverage checklist, and identifies required manual/device checks. Apply requires matching evidence, explicit owner approval, subset acknowledgement if needed and owner-reported manual evidence.
- Local durable active operation checkpoints; interrupted work does not resume itself. Export/import of a bounded text patch with baseline commit, file manifest, candidate tree, and integrity hashes. New import revision; approvals, model, tests, history and logs are not inherited.
- Linux-compatible local tests and manager, without silently searching for or calling a provider on startup. Android adapter remains Windows-only.

## Quick start
- Windows: Python 3.10+, Git, unpack into a new writable folder, run BAT-DAU.cmd.
- Linux: Python 3.10+, Git, unpack to a new writable folder, run `python -I -X utf8 manager.py --quiet`. Open the localhost URL with the token from the private terminal as its fragment.
- Both: localhost-only **8770**, independent `local/` data. Never expose port or token. Do not copy old runtime state. The CLI `agy` is optional for local test/patch operations; explicit model discovery and live AI operations may require a registered CLI and provider quota.

See [HUONG-DAN.txt](HUONG-DAN.txt) for the Vietnamese workflow.

## Test
```
python -X utf8 -m unittest discover -v
```
The fixtures are synthetic: no external Antigravity, production project, Zalo, live provider or device calls. Windows-only process wrapper test is skipped on Linux. See KIEM-THU.txt for the recorded result.

## Limits and security
A candidate workspace is NOT a network, filesystem or OS security sandbox. Run only code you trust, on a machine whose isolation and network policy you control; test code may import other code and use the process permissions. The explicit list constrains invoked test files, not their transitive execution. Full-selected means all recognized tracked test files, not all possible runtime tests. Reviewer is a separate role and copy, not necessarily a different underlying AI model; manual evidence is supplied by the owner, not verified against a real device by Manager. A portable patch contains source diff and may include sensitive code: inspect before export and use trusted private transfer. Hashes detect accidental corruption, not a maliciously re-signed patch. Baseline file content must match exactly, including line endings; imports reconstruct the candidate tree but create a fresh commit/revision, not the original commit. Only regular text modifications/additions supported; no renames, deletions, mode or binary changes. Runtime folder is private and unencrypted. Never ship it. Existing Windows Android adapter is specific to original CanhLichXe; no Android build or device verification was performed in this candidate. The Windows and Linux synthetic suites were both run; details in KIEM-THU.txt.

No production app, runtime data, credentials, signing keys or test logs included. No new license has been selected by the owner.
