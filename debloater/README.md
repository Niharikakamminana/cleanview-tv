# NEXA TV Python Debloater Toolkit

PC-side Python + ADB utilities for Android TV / Google TV. Start with read-only discovery and inventory, create a baseline snapshot before any device changes, and use explicit review/approval before debloating.

## Current scripts

- `discover.py` — connect to an authorized Android TV over ADB and list packages.
- `snapshot_restore.py` — capture package states, readable settings, and the HOME launcher into a unique JSON snapshot; restore supports a dry-run preview.
- `inventory.py` — read-only package inventory with APK path, enabled state, third-party/system indicator, and conservative review categories. It does not disable or uninstall apps.

## Inventory usage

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

Reports are saved in `debloater/reports/` with timestamped names. Existing reports are never overwritten. Reports may contain device/package details; keep them private if sharing is not intended.

## Safety notes

- Run the snapshot tool before any future debloat operation.
- Inventory labels are conservative heuristics, not malware detection or a guarantee that a package is safe to remove.
- A third-party package is not automatically unwanted.
- Protected/system and vendor packages must not be disabled automatically.
- Debloat actions should require a preview and explicit user approval, with restore instructions available.
- A JSON state snapshot is not a full system image; Android may restrict restoration of protected packages/settings.
