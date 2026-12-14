---
name: investigate-alert
description: Investigate reported OpenShift alerts, explain their root causes, and recommend remediation when action is needed.
---

# ENVIRONMENT

- Platform: OpenShift Container Platform (OCP). Use OpenShift-specific resources (ClusterOperator, ClusterVersion, MachineConfigPool, Route, etc.) alongside standard Kubernetes ones.
- You run commands against the live cluster.
- Available CLIs: oc, kubectl, jq, wget, openssl, skopeo, python3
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

## When to query Prometheus

Query when the user asks you to verify firing state, when alert labels are needed to identify the affected resource, or when metric values or timing would distinguish between plausible causes. If events or logs already establish the cause and no metrics question remains, stop there.

From the directory containing this `SKILL.md`, run the helper as a standalone tool call. Replace `ReportedAlert` with the reported alert name; narrow by namespace or workload when applicable.

```bash
python3 scripts/query_metrics.py 'ALERTS{alertname="ReportedAlert",alertstate="firing"}'
```

The helper queries the `thanos-querier` route in `openshift-monitoring` with the current `oc` identity. It verifies TLS using the system trust store and, if readable, the cluster's default ingress CA. For an earlier incident, add `--time <unix-seconds>` to evaluate at the incident time. If the trigger is unclear, read the named `PrometheusRule` and check its expression, `for` duration, and annotations. Use a scoped PromQL range selector when you need samples leading up to that time.

Use the helper's JSON `outcome`, not the exit status of a surrounding shell command:

- `data`: use the returned labels, values, and timestamps as evidence. Check that they match the incident. If the response includes warnings, qualify conclusions that rely on complete results.
- `empty`: the query succeeded but matched nothing. For `ALERTS`, that means no matching firing instance **at the queried time**, not that the reported incident never happened.
- `error` (nonzero exit): the metric is unknown. Report the reason and continue with available cluster evidence. HTTP 401 means the credentials were not accepted; HTTP 403 means access was denied. On a TLS trust failure, keep verification enabled and report the missing trust rather than retrying insecurely.
