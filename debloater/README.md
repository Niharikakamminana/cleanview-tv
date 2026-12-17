# NEXA TV Python Debloater Toolkit

PC-side Python + ADB utilities for Android TV / Google TV. Start with read-only discovery and inventory, create a baseline snapshot before any device changes, and use explicit review/approval before debloating.

## Current scripts

- `discover.py` — connect to an authorized Android TV over ADB and list packages.
- `snapshot_restore.py` — capture package states, readable settings, and the HOME launcher into a unique JSON snapshot; restore supports a dry-run preview.
- `inventory.py` — read-only package inventory with APK path, enabled state, third-party/system indicator, and conservative review categories.
- `plan_debloat.py` — review-only plan; packages default to KEEP and possible third-party apps remain unapproved.
- `execute_debloat.py` — guarded disable-only executor. Dry-run by default; live changes require approved package selection, matching snapshot/device, and exact typed confirmation. Never uninstalls.
- `verify_restore.py` — read-only package-state comparison against a snapshot; reports MATCH, MISMATCH, MISSING, UNKNOWN_CURRENT_STATE, or NOT_COMPARABLE.

## Inventory

From the repository root on Windows:

```powershell
git pull origin main
cd debloater
python inventory.py
```

If more than one ADB device is connected, choose one explicitly:

```powershell
python inventory.py --device YOUR_TV_IP:YOUR_ADB_PORT
```

Export CSV instead of JSON:

```powershell
python inventory.py --format csv
```

## Snapshot before changes

```powershell
python snapshot_restore.py snapshot --device emulator-5554
```

Replace `emulator-5554` with the exact authorized device serial/IP. Keep the snapshot file path printed by the tool.

## Review-only plan

```powershell
python plan_debloat.py reports\inventory_YOUR_TIMESTAMP.json
```

It writes a timestamped `debloat_plan_*.json` beside the inventory. Output paths must not already exist; prior reports and plans are never overwritten.

## Guarded executor — dry run first

The planner intentionally approves nothing. Only after manually reviewing a known third-party app you personally want disabled, edit that package entry to `"decision": "DISABLE"` and `"approved": true`. Never approve unknown, system, vendor, launcher, accessibility, input, or essential TV service packages.

Preview one exact package (no changes):

```powershell
python execute_debloat.py --device emulator-5554 --plan reports\debloat_plan_YOUR_TIMESTAMP.json --snapshot backups\emulator-5554\snapshot_YOUR_TIMESTAMP.json --packages com.example.app
```

Only if the plan, snapshot, and preview are correct, add `--apply`. The tool then asks for the exact phrase `NEXA-DISABLE emulator-5554`. It uses `pm disable-user --user 0`, never uninstall. Do not copy example package names blindly.

## Restore and verify

Preview restore commands:

```powershell
python snapshot_restore.py --device emulator-5554 restore --file backups\emulator-5554\snapshot_YOUR_TIMESTAMP.json --dry-run
```

Review the preview, then rerun without `--dry-run` to attempt restoration. Android may restrict some operations.

After restore, verify package states:

```powershell
python verify_restore.py --device emulator-5554 --snapshot backups\emulator-5554\snapshot_YOUR_TIMESTAMP.json
```

Optional JSON report (choose a new filename that does not exist):

```powershell
python verify_restore.py --device emulator-5554 --snapshot backups\emulator-5554\snapshot_YOUR_TIMESTAMP.json --output reports\restore_check.json
```

The verifier only compares package enabled/disabled states. It does not verify settings, launcher, app data, network behavior, or full system recovery.

## Safety and limitations

- Package classifications are heuristics, not malware detection or proof an app is safe to disable.
- Third-party means Android reports a non-system app; it does not mean unwanted.
- A state snapshot is not a full system image; Android may restrict restoration.
- Emulator packages and behavior do not represent every TV manufacturer. Validate cautiously on a target TV before a demo.
