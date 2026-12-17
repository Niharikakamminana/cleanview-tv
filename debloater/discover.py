import argparse
import re
import shutil
import subprocess
import sys


def run_adb(*args):
    """Run an ADB command and return its output."""
    result = subprocess.run(
        ["adb", *args],
        capture_output=True,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())

    return result.stdout.strip()


def discover_tv():
    """Find an Android TV advertising an ADB connection over mDNS."""
    output = run_adb("mdns", "services")

    for line in output.splitlines():
        if "_adb-tls-connect._tcp" in line:
            match = re.search(r"(\d+\.\d+\.\d+\.\d+:\d+)", line)
            if match:
                return match.group(1)

    return None


def get_connected_devices():
    """Return authorized devices already connected through ADB."""
    output = run_adb("devices")
    devices = []

    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])

    return devices


def connect_tv(target):
    """Connect to the TV and verify that ADB reports it as authorized."""
    print(f"Connecting to Android TV: {target}")
    print(run_adb("connect", target))

    devices = get_connected_devices()
    if target in devices:
        return target

    # ADB may report a canonical serial that starts with the requested target.
    for device in devices:
        if device.startswith(target):
            return device

    raise RuntimeError(
        "TV not authorized or connected. Approve the ADB prompt on the TV "
        "and check its IP address and connection port."
    )


def list_packages(device, third_party=False):
    """Read installed package names from Android TV."""
    command = ["-s", device, "shell", "pm", "list", "packages"]
    if third_party:
        command.append("-3")

    output = run_adb(*command)
    packages = [
        line.removeprefix("package:")
        for line in output.splitlines()
        if line.startswith("package:")
    ]
    return sorted(packages)


def main():
    parser = argparse.ArgumentParser(
        description="NEXA TV Android device discovery and package scanner"
    )
    parser.add_argument(
        "--ip",
        help="TV IP or IP:PORT for manual connection (defaults to port 5555)",
    )
    parser.add_argument(
        "--third-party",
        action="store_true",
        help="List only user-installed packages",
    )
    args = parser.parse_args()

    if not shutil.which("adb"):
        print("ERROR: ADB not found. Install Android SDK Platform Tools.")
        sys.exit(1)

    try:
        # If --ip is supplied, use that target instead of choosing another device.
        if args.ip:
            target = args.ip if ":" in args.ip else f"{args.ip}:5555"
            device = connect_tv(target)
        else:
            devices = get_connected_devices()
            if devices:
                device = devices[0]
                print(f"Using already-connected device: {device}")
            else:
                print("Searching for Android TV through ADB mDNS...")
                target = discover_tv()
                if not target:
                    raise RuntimeError(
                        "No TV discovered. Use --ip TV_IP:PORT or enable "
                        "ADB Wireless Debugging and ensure mDNS is available."
                    )
                device = connect_tv(target)

        print(f"\nConnected device: {device}")
        print("Scanning installed packages...\n")

        packages = list_packages(device, third_party=args.third_party)
        for package in packages:
            print(package)

        print(f"\nTotal packages found: {len(packages)}")

    except (RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"ERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
