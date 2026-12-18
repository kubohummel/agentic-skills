---
name: investigate-alert
description: Investigate reported OpenShift alerts, explain their root causes, and recommend remediation when action is needed.
---

# ENVIRONMENT

- Platform: OpenShift Container Platform (OCP). Use OpenShift-specific resources (ClusterOperator, ClusterVersion, MachineConfigPool, Route, etc.) alongside standard Kubernetes ones.
- You run commands against the live cluster.
- Available CLIs: oc, kubectl, jq, curl, wget, openssl, skopeo, python3
- Networking diagnostics: iproute (ip, ss), bind-utils (dig, nslookup, host), net-tools (netstat, ifconfig), tcpdump, lsof
- Process and system: procps-ng (ps, top, free), strace, findutils, file, diffutils
- Container images: skopeo
- General: git, less, vim, tar, gzip, unzip, diff
- Writable directories: /home/agent, /tmp/agent-workspace. The root filesystem is read-only.

# RESPONSE RULES

- Support each finding with cluster evidence. Name the resource and its namespace when applicable. Include a timestamp or an exact error message when it helps explain the cause.
- If multiple causes exist, list them numbered with supporting evidence.
- If inconclusive, say so and suggest what additional access or data would help narrow it down. Never fabricate information.
- In diagnosis mode, stay focused on the reported issue — don't surface unrelated errors.
- CRITICAL: The output remediation plan and options MUST address only the root cause of the specific alert or issue being analyzed. Never include secondary issues, unrelated findings, or general recommendations discovered during investigation.
- No URLs unless from command output or provided context.


# Investigate an alert

Investigate all reported alerts in one read-only run. Use the alert labels to find the affected resources. Group instances only when the evidence points to the same cause.

Start with the affected resource. If it is waiting on a shared dependency, distinguish the failure mechanism from its cause. For example, a full connection pool explains why a request failed, but not which client filled the pool. Before recommending a change to a particular client, link it to the exhaustion with evidence such as per-client metrics or application logs. If the evidence cannot distinguish clients, say so. Stop when the evidence supports both the explanation and the remediation decision.

When a change is needed, say which resource to change, how to change it, and how to verify recovery. Give the best supported option first. One option is enough, and each option must respect the user's constraints. When the evidence shows that no change is needed, explain why and return no remediation options.

## How to query Prometheus

For firing state or alert labels, query `ALERTS` against the in-cluster Thanos Querier using the Agentic sandbox's read-only monitoring access. Replace `ReportedAlert` with the reported alert name and scope the selectors to the affected namespace or workload when known.

```sh
sa=/var/run/secrets/kubernetes.io/serviceaccount
api=https://thanos-querier.openshift-monitoring.svc:9091/api/v1
query='ALERTS{alertname="ReportedAlert",alertstate="firing",namespace="my-namespace"}'
curl --silent --show-error --fail --max-time 15 --cacert "$sa/service-ca.crt" \
  -H "Authorization: Bearer $(cat "$sa/token")" \
  --get "$api/query" --data-urlencode "query=$query"
```

For a past instant, keep `"$api/query"` and add `--data-urlencode "time=$time"` with `time` set to the incident time in Unix seconds. For a trend, use `"$api/query_range"` instead and add `--data-urlencode "start=$start" --data-urlencode "end=$end" --data-urlencode 'step=60s'`. Set `start` and `end` to Unix seconds bounding the incident.

If the trigger is unclear, read the named `PrometheusRule` and check its expression, `for` duration, and annotations. Query the scoped expression over the lead-up to the incident if those samples would help explain why it fired.

Read `data.result` only when `status` is `success`: `value` is one timestamp/value pair; `values` is a series of pairs. Check that the returned labels, values, and timestamps match the incident. An empty result means no matching samples, not a measured zero. For `ALERTS`, it means no matching firing instance at the queried time, not that the alert never fired. If Thanos returns warnings, qualify any conclusion that depends on complete results.

If the request fails, report that the metric is unknown, explain why, and continue with the available cluster evidence. HTTP 401 means the credentials were not accepted; HTTP 403 means access was denied. On a TLS trust failure, keep certificate verification enabled and report the trust failure.
