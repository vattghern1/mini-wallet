#!/usr/bin/env python3
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

policy = Path(__file__).with_name("check-trivy.py")
fixed = {"VulnerabilityID": "TEST-FIXED", "PkgName": "example", "FixedVersion": "2.0"}
report = {
    "SchemaVersion": 2,
    "ArtifactType": "container_image",
    "Results": [{"Target": "example"}],
}
with TemporaryDirectory() as work:
    path = Path(work) / "trivy.json"
    for vulnerabilities, expected in [
        ([{**fixed, "Severity": "HIGH"}, {"Severity": "CRITICAL"}], 0),
        ([{**fixed, "Severity": "CRITICAL"}], 1),
        ([{"FixedVersion": "2.0"}], 2),
    ]:
        report["Results"][0]["Vulnerabilities"] = vulnerabilities
        path.write_text(json.dumps(report), encoding="utf-8")
        status = subprocess.run([sys.executable, policy, path], check=False).returncode
        if status != expected:
            sys.exit(f"Policy returned {status}, expected {expected}")
print("Trivy policy accepted, blocked, and rejected the expected fixtures.")
