#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from smoke_wallet import SmokeFailure, require, run_smoke

CONTEXT = "kind-mini-wallet"
CHART = Path(__file__).resolve().parents[1] / "deploy/helm/mini-wallet"


def run_rollback(args):
    helm = ["helm", "--kube-context", CONTEXT, "--namespace", args.namespace]
    kubectl = ["kubectl", "--context", CONTEXT, "-n", args.namespace]

    def payment_image():
        subprocess.run(kubectl + ["rollout", "status", "deployment/payment-service", "--timeout=180s"], check=True)
        pods = json.loads(subprocess.check_output(kubectl + [
            "get", "pods", "-l", "app.kubernetes.io/name=payment-service,app.kubernetes.io/instance=mini-wallet",
            "-o", "json",
        ]))["items"]
        ready = [
            (pod["spec"]["nodeName"], container)
            for pod in pods if "deletionTimestamp" not in pod["metadata"]
            for container in pod.get("status", {}).get("containerStatuses", [])
            if container["name"] == "app" and container["ready"]
        ]
        require(len(ready) == 1, "Expected one ready payment-service container")
        node, app = ready[0]
        deployment = json.loads(subprocess.check_output(kubectl + [
            "get", "deployment/payment-service", "-o", "json",
        ]))
        image = deployment["spec"]["template"]["spec"]["containers"][0]["image"]
        image_id = app["imageID"].removeprefix("docker-pullable://")
        if "@" in image and image_id != image:
            runtime_image = json.loads(subprocess.check_output([
                "docker", "exec", node, "crictl", "inspecti", image_id,
            ]))
            digests = runtime_image["status"].get("repoDigests") or []
            require(image in digests, f"Runtime digest differs from {image}")
        return image, image_id

    history = json.loads(subprocess.check_output(helm + ["history", "mini-wallet", "-o", "json"]))
    revisions = [str(row["revision"]) for row in history if row["status"] == "deployed"]
    require(len(revisions) == 1, "Expected one deployed Helm revision")
    revision = revisions[0]
    original, original_id = payment_image()
    require(args.next_image != original, "Choose a different payment-service image")
    print(f"Baseline revision {revision}: {original} ({original_id})", flush=True)
    run_smoke(args.base_url, 60)

    digest = ""
    tag = "dev"
    if "@" in args.next_image:
        repository, digest = args.next_image.split("@", 1)
        require(bool(re.fullmatch(r"sha256:[a-f0-9]{64}", digest)), "Invalid candidate digest")
    else:
        repository, tag = args.next_image.rsplit(":", 1)
    settings = [
        "--set-string", f"services.payment-service.repository={repository}",
        "--set-string", f"services.payment-service.digest={digest}",
        "--set-string", f"services.payment-service.tag={tag}",
    ]

    try:
        subprocess.run(helm + [
            "upgrade", "mini-wallet", str(CHART), "--reuse-values", "--wait", "--timeout", "6m", *settings,
        ], check=True)
        candidate, candidate_id = payment_image()
        require(candidate == args.next_image and candidate_id != original_id, "Candidate image did not become active")
        print(f"Candidate: {candidate} ({candidate_id})", flush=True)
        run_smoke(args.base_url, 60)
    finally:
        subprocess.run(helm + ["rollback", "mini-wallet", revision, "--wait", "--timeout", "6m"], check=True)
        current, current_id = payment_image()
        require((current, current_id) == (original, original_id), "Rollback did not restore the original image")
        print(f"Rollback restored: {current} ({current_id})", flush=True)
        run_smoke(args.base_url, 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Upgrade only payment-service, then prove Helm restores it.")
    parser.add_argument("--next-image", required=True, help="Compatible payment-service repo@digest or loaded repo:tag")
    parser.add_argument("--namespace", default=os.environ.get("WALLET_NAMESPACE", "mini-wallet"))
    parser.add_argument("--base-url", default="http://127.0.0.1:18080")
    try:
        run_rollback(parser.parse_args())
    except (SmokeFailure, subprocess.CalledProcessError) as error:
        sys.exit(f"Rollback check failed: {error}")
    except (KeyError, TypeError, ValueError, OSError):
        sys.exit("Rollback check failed: unexpected response, invalid image reference, or connection error")
