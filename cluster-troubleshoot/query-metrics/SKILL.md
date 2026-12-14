---
name: query-metrics
description: Query OpenShift metrics with PromQL when a current value or time trend would help answer the request.
---

From the Agentic sandbox, query the in-cluster Thanos Querier with the sandbox's read-only monitoring access. Replace the example expression with one scoped to the namespace, workload, or alert in question.

```sh
sa=/var/run/secrets/kubernetes.io/serviceaccount
api=https://thanos-querier.openshift-monitoring.svc:9091/api/v1
query='ALERTS{namespace="my-namespace",alertstate="firing"}'
curl --silent --show-error --fail --max-time 15 --cacert "$sa/service-ca.crt" \
  -H "Authorization: Bearer $(cat "$sa/token")" \
  --get "$api/query" --data-urlencode "query=$query"
```

For a trend, use `"$api/query_range"` with the same expression and add `--data-urlencode "start=$start" --data-urlencode "end=$end" --data-urlencode 'step=60s'`. Set `start` and `end` to Unix timestamps bounding the incident.

Read `data.result` when `status` is `success`: `value` is one timestamp/value pair; `values` is a series of pairs. An empty result means no matching samples, not a measured zero. If access fails, report that limitation rather than drawing a conclusion from missing metrics.
