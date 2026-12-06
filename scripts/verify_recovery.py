#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from smoke_wallet import SmokeFailure, WalletSmoke, require, run_smoke


def wait_for(check, seconds, description):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(2)
    raise SmokeFailure(f"Timeout waiting for {description}")


def prometheus(base_url, path):
    with urllib.request.urlopen(base_url.rstrip("/") + path, timeout=5) as response:
        result = json.load(response)
    require(result["status"] == "success", "Prometheus request did not succeed")
    return result["data"]


def query(base_url, expression):
    params = urllib.parse.urlencode({"query": expression})
    return prometheus(base_url, f"/api/v1/query?{params}")["result"]


def is_alert_firing(base_url):
    return any(
        alert["labels"].get("alertname") == "StatementServiceUnavailable" and alert["state"] == "firing"
        for alert in prometheus(base_url, "/api/v1/alerts")["alerts"]
    )


def check_metrics(base_url, prometheus_url):
    smoke = WalletSmoke(base_url)
    smoke.request("metrics on public gateway port", "GET", "/actuator/prometheus", 404, read_json=False)
    services = {"gateway-service", "user-service", "payment-service", "ledger-service", "statement-service"}
    wait_for(
        lambda: {row["metric"]["service"] for row in query(prometheus_url, 'up{job="mini-wallet"} == 1')} == services,
        60, "all five Prometheus targets to be up",
    )
    wait_for(
        lambda: {row["metric"]["service"] for row in query(
            prometheus_url,
            'count by (service) (http_server_requests_seconds_bucket{job="mini-wallet",service=~"gateway-service|payment-service"})',
        )} == {"gateway-service", "payment-service"},
        60, "gateway and payment histogram buckets",
    )
    print("Observability: all five targets are up and gateway/payment buckets are present.", flush=True)


def run_recovery(args):
    def kubectl(*arguments):
        return subprocess.check_output(
            ["kubectl", "--context", "kind-mini-wallet", "-n", args.namespace, *arguments],
            text=True,
        ).strip()

    def statement_pods():
        return kubectl("get", "pods", "-l", "app.kubernetes.io/name=statement-service", "-o", "name")

    deployment = "deployment/statement-service"
    replicas = int(kubectl("get", deployment, "-o", "jsonpath={.spec.replicas}"))
    require(replicas > 0, "Start with a running statement-service")
    run_smoke(args.base_url, 60)
    check_metrics(args.base_url, args.prometheus_url)
    require(not is_alert_firing(args.prometheus_url), "Statement alert was already firing")

    smoke = WalletSmoke(args.base_url)
    source, target = smoke.prepare()
    try:
        kubectl("scale", deployment, "--replicas=0")
        wait_for(lambda: not statement_pods(), 90, "statement pods to terminate")
        transfer = smoke.transfer(source, target)
        status = smoke.request("statement during outage", "GET", f"/api/v1/statement?walletId={source}", None,
                               read_json=False)
        require(500 <= status < 600, "Expected the gateway to report an upstream failure during the outage")
        wait_for(lambda: is_alert_firing(args.prometheus_url), 200, "StatementServiceUnavailable to fire")
        print("StatementServiceUnavailable: firing", flush=True)
    finally:
        restored_at = time.monotonic()
        print(kubectl("scale", deployment, f"--replicas={replicas}"), flush=True)
        print(kubectl("rollout", "status", deployment, "--timeout=180s"), flush=True)

    smoke.wait_statement(source, target, 90)
    print(f"Statement caught up in {time.monotonic() - restored_at:.1f} seconds after scale-up.", flush=True)
    smoke.check_replay(source, target, transfer)
    wait_for(
        lambda: not is_alert_firing(args.prometheus_url)
        and bool(query(args.prometheus_url, 'up{job="mini-wallet",service="statement-service"} == 1')),
        90, "the statement target and alert to recover",
    )
    print("StatementServiceUnavailable: resolved", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exercise recovery on the mini-wallet kind demo.")
    parser.add_argument("--base-url", default="http://127.0.0.1:18080")
    parser.add_argument("--prometheus-url", default="http://127.0.0.1:19090")
    parser.add_argument("--namespace", default=os.environ.get("WALLET_NAMESPACE", "mini-wallet"))
    try:
        run_recovery(parser.parse_args())
    except (SmokeFailure, subprocess.CalledProcessError) as error:
        sys.exit(f"Recovery check failed: {error}")
    except (KeyError, TypeError, ValueError, OSError):
        sys.exit("Recovery check failed: unexpected API response or connection error")
