# Reference architecture only
Place a TLS ingress with managed renewal and DNS in front of the SPA on a VM or
private container service. Restrict traffic to approved origins and administrative
networks. Use private application subnets and deny outbound traffic except explicit
provider destinations. Keep management, tracking and monitoring behind independent
identity controls. Use a secret manager and least-privilege service identities.

Select managed PostgreSQL with vector and compatible versions or operate PostgreSQL
with tested upgrades and off-host recovery. Separate encrypted persistent model and
dataset storage from the ephemeral API. Restore to staging before cutover. Keep
encrypted backups in a separate failure domain. Measure peak memory for models,
DB pools, CPU, storage growth, WAL, batch concurrency and dashboard latency. Start
with one API process and serialized training. Scaling needs shared artifact
consistency, per-worker metrics and coordination of database pools and jobs.
Budget separately for compute, storage, snapshots, egress, observability and
inference. No hosted service, DNS entry or cloud budget was created.
