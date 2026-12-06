#!/usr/bin/env python3
import argparse
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
import uuid


class SmokeFailure(Exception):
    pass


def require(condition, message):
    if not condition:
        raise SmokeFailure(message)


class WalletSmoke:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.token = None

    def request(self, step, method, path, expected, body=None, key=None, authenticated=True, read_json=True):
        headers = {"Accept": "application/json"}
        if self.token and authenticated:
            headers["Authorization"] = f"Bearer {self.token}"
        if key:
            headers["Idempotency-Key"] = key
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                status = response.status
                result = response.read() if read_json else None
        except urllib.error.HTTPError as error:
            status, result = error.code, None
            error.close()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise SmokeFailure(f"{step}: connection failed ({type(error).__name__})") from None
        if expected is not None:
            require(status == expected, f"{step}: expected HTTP {expected}, got {status}")
        if step != "statement poll":
            print(f"{step}: HTTP {status}", flush=True)
        return json.loads(result) if result is not None else status

    def prepare(self):
        credentials = {
            "email": f"smoke-{uuid.uuid4().hex}@example.com",
            "password": secrets.token_urlsafe(24),
        }
        self.request("register", "POST", "/api/v1/auth/register", 201, credentials, read_json=False)
        login = self.request("login", "POST", "/api/v1/auth/login", 200, credentials)
        self.token = login.get("accessToken")
        require(bool(self.token), "login: accessToken missing")
        source, target = [
            self.request(f"create wallet {label}", "POST", "/api/v1/wallets", 201, {"currency": "RUB"})["id"]
            for label in ("A", "B")
        ]
        deposit = {"type": "DEPOSIT", "amount": 100, "currency": "RUB", "targetWalletId": source}
        self.payment("deposit", deposit, str(uuid.uuid4()), 201)
        return source, target

    def payment(self, step, body, key, expected):
        payment = self.request(step, "POST", "/api/v1/payments", expected, body, key)
        require(payment.get("status") == "SUCCESS", f"{step}: payment status is not SUCCESS")
        return payment["id"]

    def transfer(self, source, target):
        body = {
            "type": "TRANSFER", "amount": 25, "currency": "RUB",
            "sourceWalletId": source, "targetWalletId": target,
        }
        key = str(uuid.uuid4())
        payment_id = self.payment("transfer", body, key, 201)
        self.check_balances(source, target)
        return body, key, payment_id

    def check_replay(self, source, target, transfer):
        body, key, payment_id = transfer
        require(self.payment("replay", body, key, 200) == payment_id, "replay: payment ID changed")
        self.check_balances(source, target)

    def check_balances(self, source, target):
        for wallet, expected in ((source, "75.00"), (target, "25.00")):
            result = self.request("wallet balance", "GET", f"/api/v1/wallets/{wallet}", 200)
            require(result.get("balance") == expected, f"balance: expected {expected}")

    def wait_statement(self, source, target, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            pairs = []
            for wallet, other, direction in ((source, target, "OUT"), (target, source, "IN")):
                rows = self.request("statement poll", "GET", f"/api/v1/statement?walletId={wallet}", 200)
                matches = [
                    row["transactionId"] for row in rows
                    if row["type"] == "TRANSFER" and row["walletId"] == wallet
                    and row["counterpartyWalletId"] == other and row["direction"] == direction
                    and row["amount"] == "25.00" and row["currency"] == "RUB"
                ]
                require(len(matches) <= 1, "statement: duplicate transfer")
                pairs.append(matches)
            if all(pairs):
                require(pairs[0] == pairs[1], "statement: transaction IDs differ")
                print("statement: both transfer entries verified", flush=True)
                return
            time.sleep(min(1, max(0, deadline - time.monotonic())))
        raise SmokeFailure("statement: transfer did not appear before timeout")

    def check_access(self, source):
        self.request("missing token", "GET", f"/api/v1/wallets/{source}", 401,
                     authenticated=False, read_json=False)
        self.request("internal route", "POST", "/internal/v1/operations", 404, read_json=False)


def run_smoke(base_url, statement_timeout):
    smoke = WalletSmoke(base_url)
    source, target = smoke.prepare()
    transfer = smoke.transfer(source, target)
    smoke.check_replay(source, target, transfer)
    smoke.wait_statement(source, target, statement_timeout)
    smoke.check_access(source)
    print("Smoke passed.")


def main():
    parser = argparse.ArgumentParser(description="Verify a mini-wallet deployment via the gateway.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--statement-timeout", type=int, default=60)
    args = parser.parse_args()
    try:
        run_smoke(args.base_url, args.statement_timeout)
    except SmokeFailure as error:
        sys.exit(f"Smoke failed: {error}")
    except (KeyError, TypeError, ValueError):
        sys.exit("Smoke failed: unexpected API response")


if __name__ == "__main__":
    main()
