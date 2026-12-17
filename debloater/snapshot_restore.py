#!/usr/bin/env python3
"""NEXA TV: snapshot Android TV package/settings/launcher state and restore it.

Backups are written to debloater/backups/<device-safe-name>/<timestamp>/.
Existing snapshots are never overwritten. The first snapshot is preserved as
the baseline; this script always creates a new timestamped snapshot.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


BACKUP_ROOT = Path(__file__).resolve().parent / "backups"
SETTINGS_NAMESPACES = ("system", "secure", "global")


def run_adb(device, *args, check=True):
    """Run an ADB command for a specific device."""
    result = subprocess.run(
        ["adb", "-s", device, *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if check and result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"ADB command failed: adb -s {device} {' '.join(args)}\n{message}")
    return result.stdout.strip(), result.returncode


def safe_device_name(device):
    """Make a device serial safe to use as a directory name."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", device)


def get_devices():
    output = subprocess.run(
        ["adb", "devices"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if output.returncode != 0:
        raise RuntimeError(output.stderr.strip() or "Could not run adb devices.")

    devices = []
    for line in output.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def parse_package_list(output):
    return sorted(
        line.removeprefix("package:").strip()
        for line in output.splitlines()
        if line.startswith("package:")
    )


def get_package_states(device):
    """Capture all installed packages and their enabled/disabled status."""
    all_output, _ = run_adb(device, "shell", "pm", "list", "packages")
    enabled_output, _ = run_adb(device, "shell", "pm", "list", "packages", "-e")
    disabled_output, _ = run_adb(device, "shell", "pm", "list", "packages", "-d")

    all_packages = parse_package_list(all_output)
    enabled_packages = set(parse_package_list(enabled_output))
    disabled_packages = set(parse_package_list(disabled_output))

    states = {}
    for package in all_packages:
        if package in disabled_packages:
            state = "disabled"
        elif package in enabled_packages:
            state = "enabled"
        else:
            # Some Android versions omit special/hidden package states from -e/-d.
            state = "unknown"
        states[package] = state
    return states


def get_settings(device):
    """Capture readable settings from Android's system, secure, and global stores."""
    settings = {}
    errors = []

    for namespace in SETTINGS_NAMESPACES:
        output, code = run_adb(
            device, "shell", "settings", "list", namespace, check=False
        )
        values = {}
        if code != 0:
            errors.append(f"Could not read settings namespace: {namespace}")
            settings[namespace] = values
            continue

        for line in output.splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key:
                values[key] = value
        settings[namespace] = values

    return settings, errors


def get_default_launcher(device):
    """Ask Android which activity currently handles the HOME intent."""
    output, code = run_adb(
        device,
        "shell",
        "cmd",
        "package",
        "resolve-activity",
        "--brief",
        "-a",
        "android.intent.action.MAIN",
        "-c",
        "android.intent.category.HOME",
        check=False,
    )
    if code != 0:
        return None, "Could not resolve HOME activity with cmd package."

    # Output format varies by Android version; keep the raw output and extract
    # a likely package/component string without assuming a single format.
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    component = None
    for line in reversed(lines):
        if "/" in line and not line.startswith("No "):
            component = line
            break

    return {
        "component": component,
        "raw_output": output,
    }, None


def create_snapshot(device):
    package_states = get_package_states(device)
    settings, settings_errors = get_settings(device)
    launcher, launcher_error = get_default_launcher(device)

    snapshot = {
        "schema_version": 1,
        "project": "NEXA TV",
        "device": device,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "package_states": package_states,
        "settings": settings,
        "default_launcher": launcher,
        "capture_warnings": settings_errors + ([launcher_error] if launcher_error else []),
        "note": (
            "This is a state snapshot, not a full system image. Android may restrict "
            "restoring protected settings or changing the HOME launcher through ADB."
        ),
    }

    device_dir = BACKUP_ROOT / safe_device_name(device)
    device_dir.mkdir(parents=True, exist_ok=True)

    # Unique timestamp plus exclusive creation: never replace an existing backup.
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    backup_path = device_dir / f"snapshot_{timestamp}.json"
    with backup_path.open("x", encoding="utf-8") as file:
        json.dump(snapshot, file, indent=2, ensure_ascii=False)
        file.write("\n")

    # Preserve the first backup explicitly as the baseline marker.
    baseline_marker = device_dir / "FIRST_BACKUP.txt"
    if not baseline_marker.exists():
        with baseline_marker.open("x", encoding="utf-8") as file:
            file.write(f"First snapshot (baseline): {backup_path.name}\n")
            file.write("Do not delete or overwrite this baseline backup.\n")

    return backup_path, snapshot


def restore_package_states(device, package_states, dry_run=False):
    restored = []
    skipped = []

    for package, state in sorted(package_states.items()):
        if state not in ("enabled", "disabled"):
            skipped.append(f"{package}: state was unknown in backup")
            continue

        action = "enable" if state == "enabled" else "disable-user"
        command = ["shell", "pm", action, package]
        if dry_run:
            print("DRY RUN: adb -s", device, *command)
            continue

        _, code = run_adb(device, *command, check=False)
        if code == 0:
            restored.append(package)
        else:
            skipped.append(f"{package}: could not {action} (system/permission restriction)")

    return restored, skipped


def restore_settings(device, settings, dry_run=False):
    restored = []
    skipped = []

    for namespace, values in settings.items():
        if namespace not in SETTINGS_NAMESPACES or not isinstance(values, dict):
            skipped.append(f"Invalid settings namespace: {namespace}")
            continue

        for key, value in values.items():
            # Avoid shell interpolation: each key/value is a separate subprocess argument.
            command = ["shell", "settings", "put", namespace, key, str(value)]
            if dry_run:
                print("DRY RUN: adb -s", device, *command)
                continue

            _, code = run_adb(device, *command, check=False)
            if code == 0:
                restored.append(f"{namespace}.{key}")
            else:
                skipped.append(f"{namespace}.{key}: write blocked or unsupported")

    return restored, skipped


def restore_launcher(device, launcher, dry_run=False):
    component = launcher.get("component") if isinstance(launcher, dict) else None
    if not component:
        return False, "Backup has no parsed launcher component; raw resolve output is retained."

    command = ["shell", "cmd", "package", "set-home-activity", component]
    if dry_run:
        print("DRY RUN: adb -s", device, *command)
        return True, "Launcher command previewed."

    _, code = run_adb(device, *command, check=False)
    if code == 0:
        return True, "Launcher restore command succeeded."
    return False, "Android rejected set-home-activity; choose the launcher in TV settings if needed."


def load_snapshot(path):
    with Path(path).open("r", encoding="utf-8") as file:
        snapshot = json.load(file)

    if snapshot.get("schema_version") != 1:
        raise RuntimeError("Unsupported or missing snapshot schema_version.")
    for key in ("package_states", "settings", "default_launcher"):
        if key not in snapshot:
            raise RuntimeError(f"Snapshot is missing required field: {key}")
    return snapshot


def main():
    parser = argparse.ArgumentParser(
        description="NEXA TV snapshot and restore utility (run before debloating)"
    )
    parser.add_argument("--device", help="ADB device serial or TV IP:PORT")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("snapshot", help="Capture package states, settings, and HOME launcher")

    restore_parser = subparsers.add_parser("restore", help="Restore state from a JSON snapshot")
    restore_parser.add_argument("--file", required=True, help="Path to the snapshot JSON")
    restore_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print restore commands without changing the TV",
    )
    args = parser.parse_args()

    if not shutil.which("adb"):
        print("ERROR: ADB not found. Install Android SDK Platform Tools.")
        sys.exit(1)

    try:
        devices = get_devices()
        if args.device:
            device = args.device
            if device not in devices:
                print(
                    f"WARNING: {device} is not listed as an authorized ADB device. "
                    "Commands may fail unless it is connected."
                )
        else:
            if len(devices) != 1:
                raise RuntimeError(
                    "Specify --device when zero or multiple ADB devices are connected. "
                    f"Authorized devices: {devices}"
                )
            device = devices[0]

        if args.command == "snapshot":
            print(f"Capturing baseline state from {device}...")
            backup_path, snapshot = create_snapshot(device)
            print(f"Snapshot saved: {backup_path}")
            print(f"Packages recorded: {len(snapshot['package_states'])}")
            print("Settings namespaces captured: " + ", ".join(SETTINGS_NAMESPACES))
            print(f"Default launcher component: {snapshot['default_launcher'].get('component')}")
            print("Existing backups were not overwritten.")
            if snapshot["capture_warnings"]:
                print("Warnings:")
                for warning in snapshot["capture_warnings"]:
                    print(f" - {warning}")

        elif args.command == "restore":
            snapshot = load_snapshot(args.file)
            print(f"Restoring snapshot created at {snapshot.get('created_at_utc')}...")
            if args.dry_run:
                print("DRY RUN: no changes will be made.")

            package_ok, package_skipped = restore_package_states(
                device, snapshot["package_states"], args.dry_run
            )
            settings_ok, settings_skipped = restore_settings(
                device, snapshot["settings"], args.dry_run
            )
            launcher_ok, launcher_message = restore_launcher(
                device, snapshot["default_launcher"], args.dry_run
            )

            print(f"Package states restored/previewed: {len(package_ok)}")
            print(f"Package states skipped: {len(package_skipped)}")
            print(f"Settings restored/previewed: {len(settings_ok)}")
            print(f"Settings skipped: {len(settings_skipped)}")
            print(f"Launcher: {launcher_message}")
            for item in package_skipped + settings_skipped:
                print(f"SKIPPED: {item}")

    except (RuntimeError, OSError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        print(f"ERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
