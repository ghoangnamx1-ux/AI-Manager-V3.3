# AI Leader Manager V3.3 (Windows)

A local browser-based manager for coordinating Antigravity CLI development workflows, tests, and human review.

## Features
- Four roles: Developer, UI/UX Designer, QA Tester, Marketing.
- Independent Git candidate workspaces, diffs, checkpoint/recovery, and human approval before applying changes.
- Independent reviewer after successful tests; bounded repair rounds.
- Python, Node.js and Flutter tests, including targeted Flutter retests.
- Windows process-tree control, timeout and captured test logs.
- Android helper for the original CanhLichXe Flutter project structure (not a generic Android deployment tool).

## Quick start
1. Install Python 3.10+ and Git on Windows. Install Antigravity CLI (`agy`) and sign in through its official flow.
2. Download or clone this repository to a writable folder. Double-click `BAT-DAU.cmd`; open http://127.0.0.1:8769/ if your browser does not open automatically.
3. Select a **trusted, clean Git working copy** and the relevant test suite. Review the candidate and test results before approving changes.

See [HUONG-DAN.txt](HUONG-DAN.txt) for the detailed Vietnamese guide.

## Test
```powershell
python -X utf8 -m unittest discover -v
```

The unit tests are simulated and do not call Antigravity or build a production application.

## Important safety notes
This is a localhost-only Windows tool, not a hosted multi-user service. Do not expose the server port to the internet. The candidate workspace is **not an OS security sandbox**: project tests, commands, and build scripts may execute with your Windows permissions. Use trusted code only. Antigravity calls may consume your provider quota. The Android adapter is specific to the original CanhLichXe project; do not use its production package IDs to install test builds over a real app. The local runtime folder contains unencrypted project data and logs; it is ignored by Git. Review inputs before sending them to an AI provider.

No production app, private runtime data, passwords, signing keys, or logs are included. The software is provided as a public source snapshot; no additional license has been selected by the owner.
