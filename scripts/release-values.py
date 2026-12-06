#!/usr/bin/env python3
import argparse
import json
import re
import sys

SERVICES = {"gateway-service", "user-service", "payment-service", "ledger-service", "statement-service"}


def main():
    parser = argparse.ArgumentParser(description="Convert the GHCR release manifest to Helm values (JSON).")
    parser.add_argument("manifest", type=argparse.FileType(encoding="utf-8"))
    args = parser.parse_args()
    try:
        manifest = json.load(args.manifest)
        if not re.fullmatch(r"[a-f0-9]{40}", manifest["gitSha"]) or set(manifest["images"]) != SERVICES:
            raise ValueError
        values = {}
        for service, artifact in manifest["images"].items():
            ref, digest = artifact["image"].split("@")
            if not re.fullmatch(rf"ghcr\.io/[a-z0-9_.-]+/mini-wallet-{service}", ref):
                raise ValueError
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                raise ValueError
            if artifact["platform"] != "linux/amd64":
                raise ValueError
            values[service] = {"repository": ref, "digest": digest}
        print(json.dumps({"services": values}, indent=2))
    except (KeyError, TypeError, ValueError):
        sys.exit("Invalid release manifest. Expected five GHCR digest references for linux/amd64.")


if __name__ == "__main__":
    main()
