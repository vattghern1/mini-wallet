#!/usr/bin/env python3
import argparse
import json
import sys


def report_status(report):
    if report.get("SchemaVersion") != 2 or report.get("ArtifactType") != "container_image":
        raise ValueError("unexpected Trivy report format")
    results = report["Results"]
    if not results:
        raise ValueError("Trivy did not report any scanned targets")
    blocking = [
        (item["VulnerabilityID"], item["PkgName"])
        for result in results
        for item in result.get("Vulnerabilities") or []
        if item["Severity"] == "CRITICAL" and (item.get("FixedVersion") or "").strip()
    ]
    for vulnerability, package in sorted(set(blocking)):
        print(f"Blocking vulnerability {vulnerability} in {package}")
    return int(bool(blocking))


def main():
    parser = argparse.ArgumentParser(description="Fail on critical image vulnerabilities with an available fix.")
    parser.add_argument("report", type=argparse.FileType(encoding="utf-8"))
    args = parser.parse_args()
    try:
        return report_status(json.load(args.report))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Invalid Trivy report: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
