# Private telemetry
Start the core demo, then run
`docker compose --env-file deployment/private/demo.env --profile monitoring up -d --wait --no-deps prometheus grafana`.
Access Grafana on loopback port 3000 with its private initial Admin credential.
Rotate it after first use. The provisioned Inventra datasource points to
http://prometheus:9090. Verify the six dashboards against /metrics on the private
API. Confirm timestamps advance before interpreting empty panels.

Prometheus scrapes every 30 seconds with an eight-second timeout and 14-day
retention. Use promtool check config /etc/prometheus/prometheus.yml inside the
Prometheus container. Review rules.yml before changing thresholds. Absence of
the target or database for two minutes, five server errors in five minutes,
p95 above two seconds with more than 50 requests, any recent failed pipeline or
integrity check, and three recent workflow failures are provisional signals.
Inspect the hold periods in the rules. No Alertmanager or delivery is configured.
