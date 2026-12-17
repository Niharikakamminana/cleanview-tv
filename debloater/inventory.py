#!/usr/bin/env python3
"""NEXA TV read-only package inventory.

Collects package names, APK paths, enabled/disabled state, and conservative
review labels from an Android device through ADB. It NEVER changes the device.
"""

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "reports"

# Conservative names for Android components that should never be offered as
# ordinary debloat candidates. This is a guardrail, not a complete OEM list.
PROTECTED_EXACT = {
    "android",
    "com.android.systemui",
    "com.android.settings",
    "com.android.providers.settings",
    "com.android.providers.media",
    "com.android.providers.telephony",
    "com.android.providers.downloads",
    "com.android.packageinstaller",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.google.android.permissioncontroller",
    "com.android.permissioncontroller",
    "com.google.android.tvlauncher",
    "com.android.tv",
}
PROTECTED_PREFIXES = (
    "com.android.",
    "com.google.android.",
    "com.google.",
    "com.droidlogic.",
    "com.mediatek.",
    "com.qualcomm.",
    "com.samsung.android.",
    "com.sony.",
    "com.tv.",
)


def adb(*args, device=None, check=True):
    """Run ADB safely using argument lists (no shell interpolation)."""
    command = ["adb"]
    if device:
        command += ["-s", device]
    command += list(args)
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=60, check=False
    )
    if check and result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or
                           f"ADB command failed: {' '.join(command)}")
    return result.stdout.strip(), result.returncode


def get_authorized_devices():
    output, _ = adb("devices")
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def parse_packages(output):
    packages = set()
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("package:"):
            package = line[len("package:"):].strip().split()[0]
            if package:
                packages.add(package)
    return packages


def package_paths(device):
    """Read pm list packages -f output as package => APK path."""
    output, _ = adb("shell", "pm", "list", "packages", "-f", device=device)
    result = {}
    for line in output.splitlines():
        if not line.startswith("package:"):
            continue
        value = line[len("package:"):].strip()
        if "=" not in value:
            continue
        apk_path, package = value.rsplit("=", 1)
        result[package.strip()] = apk_path.strip()
    return result


def classify(package, is_third_party):
    """Return cautious labels; package-name rules are not malware detection."""
    if package in PROTECTED_EXACT or package.startswith(PROTECTED_PREFIXES):
        return {
            "category": "protected_system",
            "review": "Do not offer as a routine debloat target",
            "reason": "Matches a conservative Android/OEM/system package rule.",
        }
    if is_third_party:
        return {
            "category": "user_installed_review",
            "review": "Possible user-app removal candidate; confirm with user",
            "reason": "ADB reports this as a third-party package; this does not prove it is unwanted.",
        }
    return {
        "category": "system_review",
        "review": "Manual review only; do not disable automatically",
        "reason": "System or vendor package not matched by the protected-name rules.",
    }


def collect_inventory(device):
    all_output, _ = adb("shell", "pm", "list", "packages", device=device)
    third_output, _ = adb("shell", "pm", "list", "packages", "-3", device=device)
    enabled_output, _ = adb("shell", "pm", "list", "packages", "-e", device=device)
    disabled_output, _ = adb("shell", "pm", "list", "packages", "-d", device=device)

    all_packages = parse_packages(all_output)
    third_party = parse_packages(third_output)
    enabled = parse_packages(enabled_output)
    disabled = parse_packages(disabled_output)
    paths = package_paths(device)

    records = []
    for package in sorted(all_packages):
        if package in disabled:
            state = "disabled"
        elif package in enabled:
            state = "enabled"
        else:
            state = "unknown"

        classification = classify(package, package in third_party)
        records.append({
            "package": package,
            "apk_path": paths.get(package),
            "install_type": "third_party" if package in third_party else "system_or_vendor",
            "enabled_state": state,
            **classification,
        })

    return records


def write_report(records, device, output_path, report_format):
    report = {
        "schema_version": 1,
        "project": "NEXA TV",
        "device": device,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
        "package_count": len(records),
        "counts": {
            "protected_system": sum(r["category"] == "protected_system" for r in records),
            "system_review": sum(r["category"] == "system_review" for r in records),
            "user_installed_review": sum(r["category"] == "user_installed_review" for r in records),
            "enabled": sum(r["enabled_state"] == "enabled" for r in records),
            "disabled": sum(r["enabled_state"] == "disabled" for r in records),
            "unknown_state": sum(r["enabled_state"] == "unknown" for r in records),
        },
        "limitations": [
            "This report does not determine whether an app is malware.",
            "Package-name rules are conservative heuristics and may not cover every OEM component.",
            "Third-party means ADB reports the package as non-system; it does not mean the app is unwanted.",
            "No packages were enabled, disabled, removed, or modified.",
        ],
        "packages": records,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents accidental replacement of an earlier report.
    with output_path.open("x", encoding="utf-8", newline="") as file:
        if report_format == "json":
            json.dump(report, file, indent=2, ensure_ascii=False)
            file.write("\n")
        else:
            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "package", "apk_path", "install_type", "enabled_state",
                    "category", "review", "reason",
                ],
            )
            writer.writeheader()
            writer.writerows(records)
    return report


def main():
    parser = argparse.ArgumentParser(
        description="NEXA TV read-only Android package inventory; makes no device changes."
    )
    parser.add_argument("--device", help="ADB serial or TV IP:PORT")
    parser.add_argument("--output", help="Report path (must not already exist)")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    args = parser.parse_args()

    if not shutil.which("adb"):
        print("ERROR: ADB not found. Install Android SDK Platform Tools and add adb to PATH.")
        sys.exit(1)

    try:
        devices = get_authorized_devices()
        if args.device:
            device = args.device
            if device not in devices:
                raise RuntimeError(
                    f"Device '{device}' is not authorized in 'adb devices'. "
                    f"Available devices: {devices}"
                )
        elif len(devices) == 1:
            device = devices[0]
        else:
            raise RuntimeError(
                "Specify --device when zero or multiple authorized devices are present. "
                f"Available devices: {devices}"
            )

        print(f"Reading package inventory from: {device}")
        print("READ-ONLY MODE: no apps or settings will be changed.")
        records = collect_inventory(device)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        extension = "json" if args.format == "json" else "csv"
        output_path = Path(args.output) if args.output else (
            DEFAULT_OUTPUT_DIR / f"inventory_{timestamp}.{extension}"
        )
        report = write_report(records, device, output_path, args.format)

        print(f"Packages inventoried: {report['package_count']}")
        for category, count in report["counts"].items():
            print(f"  {category}: {count}")
        print(f"Report saved: {output_path}")
        print("No device changes were made.")

    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print(f"ERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
