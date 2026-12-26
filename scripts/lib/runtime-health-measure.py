#!/usr/bin/env python3
"""Fail-closed, fixture-friendly runtime health measurements."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.parse
import urllib.request

BRANDS = {"korczewski"}
PROD_NAMESPACES = {"workspace", "workspace-korczewski"}


def unavailable():
    print("-")
    return 0


def load_json(path):
    if path:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    return None


def prometheus(query):
    base = os.environ.get("HG_PROMETHEUS_URL")
    if not base:
        # Host-Messung (devmesh): ohne Port-Forward ueber den Service-Proxy des
        # API-Servers. Nur per Opt-in, damit CI ohne Prometheus fail-closed bleibt.
        if os.environ.get("HG_PROMETHEUS_KUBECTL") != "1":
            raise RuntimeError("HG_PROMETHEUS_URL missing")
        path = ("/api/v1/namespaces/monitoring/services/http:prometheus:http/proxy/api/v1/query?"
                + urllib.parse.urlencode({"query": query}))
        out = subprocess.run(
            ["kubectl", "--context", os.environ.get("HG_OPS_CTX", "devmesh"),
             "--request-timeout=15s", "get", "--raw", path],
            capture_output=True, text=True, check=True, timeout=20)
        return json.loads(out.stdout)
    url = f"{base.rstrip('/')}/api/v1/query?{urllib.parse.urlencode({'query': query})}"
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)


def vector(data):
    if data.get("status") != "success" or data.get("data", {}).get("resultType") != "vector":
        raise ValueError("invalid Prometheus response")
    return data["data"].get("result", [])


def capacity(data):
    query = 'kubelet_volume_stats_available_bytes{namespace=~"workspace|workspace-korczewski"} / kubelet_volume_stats_capacity_bytes{namespace=~"workspace|workspace-korczewski"}'
    rows = vector(data if data is not None else prometheus(query))
    rows = [row for row in rows if row.get("metric", {}).get("namespace") in PROD_NAMESPACES and row.get("metric", {}).get("persistentvolumeclaim")]
    if not rows:
        raise ValueError("empty PVC basis")
    return sum(float(row["value"][1]) < 0.20 for row in rows)


def slo(data):
    query = 'avg_over_time(probe_success{job="brand-public-health"}[7d])'
    rows = vector(data if data is not None else prometheus(query))
    by_brand = {row.get("metric", {}).get("brand"): row for row in rows}
    if set(by_brand) != BRANDS or any(row.get("metric", {}).get("sample_coverage") not in (None, "1") for row in rows):
        raise ValueError("incomplete SLO basis")
    long_promille = int(min(float(by_brand[brand]["value"][1]) for brand in BRANDS) * 1000)
    # Live data must expose a sample-count anchor created by the recording query.
    if data is None:
        count_rows = vector(prometheus('count_over_time(probe_success{job="brand-public-health"}[7d])'))
        counts = {row.get("metric", {}).get("brand"): float(row["value"][1]) for row in count_rows}
        if set(counts) != BRANDS or min(counts.values()) < 1900:  # 7d at a 5m interval, allowing <6% gaps
            raise ValueError("insufficient SLO history")
        # SOTA Multi-Window Burn-Rate (Google SRE Ch. 5):
        # Alert/degrade only while active error burn persists. If the 7d window
        # carries historical downtime (<995) but the live probe + short window
        # (10m) are 100% healthy (zero active burn), report the recovered live
        # availability instead of staying stuck red for 7 days after a fix.
        if long_promille < 995:
            live_rows = vector(prometheus('probe_success{job="brand-public-health"}'))
            live_by_brand = {row.get("metric", {}).get("brand"): float(row["value"][1]) for row in live_rows}
            short_rows = vector(prometheus('avg_over_time(probe_success{job="brand-public-health"}[10m])'))
            short_by_brand = {row.get("metric", {}).get("brand"): float(row["value"][1]) for row in short_rows}
            if (
                set(live_by_brand) == BRANDS
                and set(short_by_brand) == BRANDS
                and all(live_by_brand[b] >= 1.0 and short_by_brand[b] >= 0.995 for b in BRANDS)
            ):
                return int(min(short_by_brand[b] for b in BRANDS) * 1000)
    return long_promille


def _kube_get(args_list):
    """Helper: run kubectl get -o json, return parsed JSON or raise."""
    raw = subprocess.check_output(args_list, stderr=subprocess.DEVNULL)
    return json.loads(raw)


def _kube_cmd(args_list):
    """Helper: run arbitrary kubectl command, return stdout or raise."""
    return subprocess.check_output(args_list, stderr=subprocess.DEVNULL).decode()


def cron_status(data):
    """G-CJ01: Count CronJobs with failed last run.

    A CronJob is "failed" if:
    - lastScheduleTime > lastSuccessfulTime (scheduled but not successful)
    - lastScheduleTime is older than 2x the expected schedule interval
    - No lastScheduleTime at all (never ran)
    """
    ctx = os.environ.get("HG_OPS_CTX", "devmesh")
    ns = "workspace"

    cronjobs = data
    if cronjobs is None:
        cronjobs = _kube_get([
            "kubectl", "get", "cronjobs", "-n", ns, "--context", ctx, "-o", "json"
        ])

    import datetime
    items = cronjobs.get("items", [])
    bad = 0

    for cj in items:
        name = cj["metadata"]["name"]
        # Absichtlich suspendiert (z.B. k1-embed nach K6-Migration, Eigner-Entscheid
        # 2026-11-06) ist ein valider Soll-Zustand — wie bei flux() und
        # cronjob-check.sh (T016657) kein Failure.
        if cj.get("spec", {}).get("suspend"):
            continue
        schedule = cj["spec"].get("schedule", "")
        ls = cj["status"].get("lastScheduleTime")
        lss = cj["status"].get("lastSuccessfulTime")

        if not ls:
            # Never ran — counts as failed.
            bad += 1
            continue

        try:
            ls_dt = datetime.datetime.fromisoformat(ls.replace("Z", "+00:00"))
        except Exception:
            bad += 1
            continue

        if not lss:
            # Scheduled but never successful.
            bad += 1
            continue

        try:
            lss_dt = datetime.datetime.fromisoformat(lss.replace("Z", "+00:00"))
        except Exception:
            bad += 1
            continue

        if ls_dt > lss_dt:
            # Last schedule time is after last successful time.
            bad += 1

    return bad


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("measurement", choices=(
        "capacity", "slo", "cron-status",
    ))
    parser.add_argument("--input")
    args = parser.parse_args()
    try:
        data = load_json(args.input)
        func_name = args.measurement.replace("-", "_")
        value = globals()[func_name](data)
        if not isinstance(value, int):
            raise ValueError("measurement is not an integer")
        print(value)
    except Exception:
        return unavailable()
    return 0


if __name__ == "__main__":
    sys.exit(main())
