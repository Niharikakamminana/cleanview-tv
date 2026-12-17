#!/usr/bin/env python3
"""NEXA TV: guarded disable-only executor for manually approved packages.

Default behavior is a dry run. This tool never uninstalls packages. Live changes
require --apply, a matching device/snapshot, explicit package selection, and
typing the exact confirmation phrase. Heuristic inventory labels are not proof
that an app is safe to disable.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


PROTECTED_PREFIXES = (
    "android", "com.android.", "com.google.", "com.droidlogic.",
    "com.mediatek.", "com.qualcomm.", "com.samsung.android.",
    "com.sony.", "com.tv.",
)
REQUIRED_PLAN_FIELDS = {
    "package", "current_state", "inventory_category", "decision", "approved"
}


def adb(device, *args, check=True):
    command = ["adb", "-s", device, *args]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if check and result.returncode:
        raise RuntimeError(
            result.stderr.strip() or result.stdout.strip()
            or f"ADB command failed: {' '.join(command)}"
        )
    return result.stdout.strip(), result.returncode


def authorized_devices():
    result = subprocess.run(
        ["adb", "devices"], capture_output=True, text=True, timeout=30
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not list ADB devices.")
    return [
        parts[0] for line in result.stdout.splitlines()[1:]
        if len(parts := line.split()) >= 2 and parts[1] == "device"
    ]


def package_set(output):
    return {
        line.strip().removeprefix("package:").strip()
        for line in output.splitlines()
        if line.strip().startswith("package:")
    }


def load_json(path, label):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read {label} JSON: {exc}") from exc


def validate_package_name(package):
    if not isinstance(package, str) or not re.fullmatch(
        r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", package
    ):
        raise ValueError(f"Invalid Android package name: {package!r}")
    if package.startswith(PROTECTED_PREFIXES):
        raise ValueError(f"Protected system/vendor package rejected: {package}")
    return package


def approved_targets(plan, requested):
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise ValueError("Unsupported or invalid plan schema_version.")
    if not isinstance(plan.get("packages"), list):
        raise ValueError("Plan must contain a packages array.")

    records = {}
    for index, item in enumerate(plan["packages"]):
        if not isinstance(item, dict) or not REQUIRED_PLAN_FIELDS.issubset(item):
            raise ValueError(f"Plan package record {index} is incomplete.")
        package = validate_package_name(item["package"])
        if package in records:
            raise ValueError(f"Duplicate package in plan: {package}")
        records[package] = item

    targets = []
    for raw in requested:
        package = validate_package_name(raw.strip())
        if package in targets:
            raise ValueError(f"Duplicate requested package: {package}")
        item = records.get(package)
        if not item:
            raise ValueError(f"Package is not present in the supplied plan: {package}")
        if item.get("inventory_category") != "user_installed_review":
            raise ValueError(f"Only third-party review entries can be targeted: {package}")
        if item.get("decision") != "DISABLE" or item.get("approved") is not True:
            raise ValueError(
                f"{package} is not manually approved. In plan set decision='DISABLE' "
                "and approved=true after reviewing it."
            )
        if item.get("current_state") != "enabled":
            raise ValueError(f"{package} was not recorded as enabled in the plan.")
        targets.append(package)

    if not targets:
        raise ValueError("Select at least one package with --packages.")
    return targets


def validate_snapshot(snapshot, device, targets):
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise ValueError("Unsupported or invalid snapshot schema_version.")
    if snapshot.get("device") != device:
        raise ValueError(
            f"Snapshot device {snapshot.get('device')!r} does not match {device!r}."
        )
    states = snapshot.get("package_states")
    if not isinstance(states, dict):
        raise ValueError("Snapshot is missing package_states.")
    for package in targets:
        if states.get(package) != "enabled":
            raise ValueError(
                f"Snapshot must show {package} as enabled before this action."
            )


def main():
    parser = argparse.ArgumentParser(
        description="NEXA TV guarded package disable tool (dry-run by default)."
    )
    parser.add_argument("--device", required=True, help="Exact authorized ADB serial/IP:PORT")
    parser.add_argument("--plan", required=True, help="Manually reviewed debloat plan JSON")
    parser.add_argument("--snapshot", required=True, help="Pre-change snapshot JSON for this device")
    parser.add_argument(
        "--packages", required=True,
        help="Comma-separated exact package names; only approved plan entries accepted",
    )
    parser.add_argument(
        "--apply", action="store_true",
        help="Actually disable selected packages (without uninstalling)",
    )
    args = parser.parse_args()

    if not shutil.which("adb"):
        print("ERROR: ADB not found. Install Android SDK Platform Tools and add adb to PATH.")
        sys.exit(1)

    try:
        targets = approved_targets(load_json(args.plan, "plan"), args.packages.split(","))
        snapshot = load_json(args.snapshot, "snapshot")
        validate_snapshot(snapshot, args.device, targets)

        devices = authorized_devices()
        if args.device not in devices:
            raise RuntimeError(
                f"Device {args.device!r} is not authorized. Available devices: {devices}"
            )

        installed = package_set(adb(args.device, "shell", "pm", "list", "packages")[0])
        for package in targets:
            if package not in installed:
                raise RuntimeError(f"Package is no longer installed: {package}")

        print("NEXA TV SAFE DEBLOAT EXECUTOR")
        print(f"Device: {args.device}")
        print(f"Snapshot verified: {snapshot.get('created_at_utc', 'timestamp unavailable')}")
        print("Action: disable-user only (no uninstall, no settings changes)")
        print("Selected packages:")
        for package in targets:
            print(f"  - {package}")
        if not args.apply:
            print("DRY RUN: no device changes were made.")
            print("Review the plan and snapshot carefully before using --apply.")
            return

        print("WARNING: Disabling apps can affect TV features or vendor behavior.")
        confirmation = input(
            f"Type NEXA-DISABLE {args.device} to proceed with these packages: "
        ).strip()
        if confirmation != f"NEXA-DISABLE {args.device}":
            print("Confirmation did not match. Cancelled; no changes made.")
            return

        successes, failures = [], []
        for package in targets:
            _, code = adb(args.device, "shell", "pm", "disable-user", "--user", "0", package, check=False)
            if code:
                failures.append(f"{package}: Android rejected disable-user")
                continue
            disabled = package_set(
                adb(args.device, "shell", "pm", "list", "packages", "-d")[0]
            )
            if package in disabled:
                successes.append(package)
                print(f"DISABLED and verified: {package}")
            else:
                failures.append(f"{package}: command returned success but state not verified")
                print(f"VERIFY FAILED: {package}")

        print(f"Disabled and verified: {len(successes)}")
        print(f"Failed or unverified: {len(failures)}")
        for failure in failures:
            print(f"  - {failure}")
        print("If anything behaves unexpectedly, use snapshot_restore.py restore with the snapshot.")
        print("Android may restrict package state changes; restore is best-effort.")

    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
