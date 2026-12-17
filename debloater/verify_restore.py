#!/usr/bin/env python3
"""NEXA TV read-only post-restore verifier.

Compares current Android package enabled/disabled states with a saved snapshot.
It does not change packages or settings and does not claim full device recovery.
"""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def adb(device, *args):
    command = ["adb", "-s", device, *args]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(
            result.stderr.strip() or result.stdout.strip()
            or f"ADB command failed: {' '.join(command)}"
        )
    return result.stdout.strip()


def authorized_devices():
    result = subprocess.run(
        ["adb", "devices"], capture_output=True, text=True, timeout=30
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not list ADB devices.")
    devices = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def parse_packages(output):
    return {
        line.strip().removeprefix("package:").strip()
        for line in output.splitlines()
        if line.strip().startswith("package:")
    }


def current_package_states(device):
    all_packages = parse_packages(adb(device, "shell", "pm", "list", "packages"))
    enabled = parse_packages(adb(device, "shell", "pm", "list", "packages", "-e"))
    disabled = parse_packages(adb(device, "shell", "pm", "list", "packages", "-d"))

    states = {}
    for package in all_packages:
        if package in disabled:
            states[package] = "disabled"
        elif package in enabled:
            states[package] = "enabled"
        else:
            states[package] = "unknown"
    return states


def load_snapshot(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read snapshot JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("Unsupported or invalid snapshot schema_version.")
    if not isinstance(data.get("package_states"), dict):
        raise ValueError("Snapshot has no valid package_states object.")
    if not data.get("device"):
        raise ValueError("Snapshot does not identify its device.")
    return data


def compare(snapshot_states, actual_states):
    rows = []
    for package, expected in sorted(snapshot_states.items()):
        actual = actual_states.get(package, "not_installed")
        if expected not in ("enabled", "disabled"):
            result = "NOT_COMPARABLE"
        elif actual == "not_installed":
            result = "MISSING"
        elif actual == "unknown":
            result = "UNKNOWN_CURRENT_STATE"
        elif actual == expected:
            result = "MATCH"
        else:
            result = "MISMATCH"
        rows.append({
            "package": package,
            "snapshot_state": expected,
            "current_state": actual,
            "result": result,
        })
    return rows


def main():
    parser = argparse.ArgumentParser(
        description="Read-only NEXA TV package-state verification against a snapshot."
    )
    parser.add_argument("--device", required=True, help="Exact authorized ADB serial/IP:PORT")
    parser.add_argument("--snapshot", required=True, help="Snapshot JSON created by snapshot_restore.py")
    parser.add_argument("--output", help="Optional JSON report path (must not exist)")
    args = parser.parse_args()

    if not shutil.which("adb"):
        print("ERROR: ADB not found. Install Android SDK Platform Tools and add adb to PATH.")
        sys.exit(1)

    try:
        snapshot = load_snapshot(args.snapshot)
        if snapshot["device"] != args.device:
            raise ValueError(
                f"Snapshot belongs to {snapshot['device']!r}, not {args.device!r}."
            )
        devices = authorized_devices()
        if args.device not in devices:
            raise RuntimeError(
                f"Device {args.device!r} is not authorized. Available devices: {devices}"
            )

        actual = current_package_states(args.device)
        rows = compare(snapshot["package_states"], actual)
        counts = {
            result: sum(row["result"] == result for row in rows)
            for result in ("MATCH", "MISMATCH", "MISSING", "UNKNOWN_CURRENT_STATE", "NOT_COMPARABLE")
        }
        report = {
            "schema_version": 1,
            "project": "NEXA TV",
            "device": args.device,
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "snapshot_created_at_utc": snapshot.get("created_at_utc"),
            "read_only": True,
            "package_count_checked": len(rows),
            "counts": counts,
            "packages": rows,
            "limitations": [
                "Verifies package enabled/disabled states only.",
                "Does not verify settings, launcher, app data, network behavior, or full system recovery.",
                "Android may report unknown package states on some versions.",
                "No device changes were made.",
            ],
        }

        print("NEXA TV RESTORE VERIFICATION — READ ONLY")
        print(f"Device: {args.device}")
        print(f"Snapshot: {args.snapshot}")
        print(f"Packages checked: {len(rows)}")
        for label, count in counts.items():
            print(f"  {label}: {count}")
        mismatches = [row for row in rows if row["result"] != "MATCH"]
        if mismatches:
            print("Items needing review:")
            for row in mismatches[:30]:
                print(
                    f"  {row['package']}: expected={row['snapshot_state']}, "
                    f"current={row['current_state']} ({row['result']})"
                )
            if len(mismatches) > 30:
                print(f"  ... and {len(mismatches) - 30} more")
        else:
            print("All comparable package states match the snapshot.")
        print("READ-ONLY: no device changes were made.")

        if args.output:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8") as file:
                json.dump(report, file, indent=2, ensure_ascii=False)
                file.write("\n")
            print(f"Verification report saved: {output}")

    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
