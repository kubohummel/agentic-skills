"""Run one read-only PromQL instant query using the current OpenShift identity."""

import argparse
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
import ssl
import subprocess
from urllib.parse import urlencode


def oc(*args, optional=False):
    proc = subprocess.run(["oc", *args], capture_output=True, text=True, timeout=15)
    if proc.returncode or not proc.stdout.strip():
        if optional:
            return ""
        raise ValueError(f"oc {' '.join(args)} returned no usable value (exit {proc.returncode})")
    return proc.stdout.strip()


def query(expression, at=None):
    host = oc("-n", "openshift-monitoring", "get", "route", "thanos-querier", "-o", "jsonpath={.spec.host}")
    context = ssl.create_default_context()
    ca = oc("-n", "openshift-config-managed", "get", "configmap", "default-ingress-cert",
            "-o", r"jsonpath={.data.ca-bundle\.crt}", optional=True)
    if ca:
        context.load_verify_locations(cadata=ca)
    token = oc("whoami", "-t")
    params = {"query": expression}
    if at is not None:
        params["time"] = at

    # HTTPSConnection verifies the named host and does not follow redirects with the token.
    with closing(HTTPSConnection(host, context=context, timeout=20)) as conn:
        conn.request("GET", "/api/v1/query?" + urlencode(params), headers={"Authorization": "Bearer " + token})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Thanos returned HTTP {response.status}")
        payload = json.load(response)

    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("Thanos did not return a successful query response")
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("result"), list):
        raise ValueError("Thanos response is missing a query result")
    result = data["result"]
    if not result and payload.get("warnings"):
        raise ValueError(f"Empty result with query warnings: {payload['warnings']}")
    answer = {"outcome": "data" if result else "empty", "result": result}
    if payload.get("warnings"):
        answer["warnings"] = payload["warnings"]
    return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expression", help="PromQL expression")
    parser.add_argument("--time", type=int, help="evaluate at this Unix timestamp in seconds")
    args = parser.parse_args()
    try:
        answer = query(args.expression, args.time)
    except (OSError, HTTPException, subprocess.TimeoutExpired, ValueError) as exc:
        print(json.dumps({"outcome": "error", "reason": str(exc)}))
        return 1
    print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
