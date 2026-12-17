#!/usr/bin/env python3
"""Create a safe, review-only debloat plan from a NEXA TV inventory report.

This tool never contacts ADB and never changes a device. It only reads a JSON
inventory and writes a proposed plan. All packages default to KEEP.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


PLAN_SCHEMA_VERSION = 1
NEVER_TARGET_CATEGORIES = {"protected_system", "system_review"}
REQUIRED_INVENTORY_FIELDS = {"package", "category", "enabled_state", "install_type"}


def load_inventory(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read valid inventory JSON: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("packages"), list):
        raise ValueError("Inventory must be a JSON object containing a packages array.")
    if data.get("schema_version") != 1:
        raise ValueError("Unsupported inventory schema_version; expected 1.")

    seen = set()
    for index, record in enumerate(data["packages"]):
        if not isinstance(record, dict) or not REQUIRED_INVENTORY_FIELDS.issubset(record):
            raise ValueError(f"Package record {index} is missing required fields.")
        package = record["package"]
        if not isinstance(package, str) or not package.strip() or any(c.isspace() for c in package):
            raise ValueError(f"Invalid package name at record {index}.")
        if package in seen:
            raise ValueError(f"Duplicate package in inventory: {package}")
        seen.add(package)
    return data


def build_plan(inventory):
    entries = []
    for record in inventory["packages"]:
        category = record["category"]
        install_type = record["install_type"]
        state = record["enabled_state"]

        # Only third-party apps are surfaced for human review. Nothing is
        # automatically approved or marked safe to disable.
        if category == "user_installed_review" and install_type == "third_party":
            recommendation = "REVIEW_ONLY"
            rationale = (
                "Third-party package detected. Confirm app identity, purpose, "
                "dependencies, and recovery path before considering changes."
            )
        else:
            recommendation = "KEEP"
            rationale = (
                "System/vendor or unclassified package. NEXA TV does not propose "
                "disabling this package in the review-only planner."
            )

        entries.append({
            "package": record["package"],
            "current_state": state,
            "inventory_category": category,
            "install_type": install_type,
            "decision": "KEEP",
            "recommendation": recommendation,
            "approved": False,
            "rationale": rationale,
        })

    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "project": "NEXA TV",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_inventory": str(inventory.get("device", "unknown")),
        "mode": "review_only",
        "device_changes_performed": False,
        "warning": (
            "This is not an execution file. All packages remain KEEP and "
            "unapproved. Package classification is heuristic; review manually."
        ),
        "package_count": len(entries),
        "review_count": sum(e["recommendation"] == "REVIEW_ONLY" for e in entries),
        "keep_count": sum(e["recommendation"] == "KEEP" for e in entries),
        "packages": entries,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Generate a non-executable, review-only NEXA TV debloat plan."
    )
    parser.add_argument("inventory", help="Path to inventory JSON from inventory.py")
    parser.add_argument("--output", help="Plan JSON output path (must not exist)")
    args = parser.parse_args()

    source = Path(args.inventory)
    if not source.is_file():
        print(f"ERROR: Inventory file not found: {source}")
        sys.exit(1)

    try:
        inventory = load_inventory(source)
        plan = build_plan(inventory)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        output = Path(args.output) if args.output else (
            source.parent / f"debloat_plan_{timestamp}.json"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive mode prevents overwriting any previous plan.
        with output.open("x", encoding="utf-8") as file:
            json.dump(plan, file, indent=2, ensure_ascii=False)
            file.write("\n")

        print("NEXA TV DEBLOAT PLAN — REVIEW ONLY")
        print(f"Inventory packages: {plan['package_count']}")
        print(f"KEEP: {plan['keep_count']}")
        print(f"REVIEW_ONLY: {plan['review_count']}")
        print("Approved for changes: 0")
        print("Device changes performed: No")
        print(f"Plan saved: {output}")
        print("This plan cannot disable or uninstall packages.")
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
