# Northstar Operations Handbook

## Service level objectives

The Northstar API has a monthly availability target of 99.95%. The latency objective is that 95% of read requests complete within 350 milliseconds and 95% of write requests complete within 700 milliseconds. Error-budget burn is reviewed every Monday by the platform team.

## Incident severity

SEV-1 means a complete customer-facing outage, confirmed data loss, or a security incident affecting production. The incident commander must page executive support and security within 10 minutes. SEV-2 means major degradation without confirmed data loss. The incident commander opens a shared incident channel and assigns operations, communications, and scribe roles.

## Rollback policy

Every production deployment must have a tested rollback path. Roll back immediately when the deployment causes sustained error rates above 3%, p95 latency above twice the service objective for 10 minutes, or evidence of data corruption. The on-call engineer may initiate rollback without manager approval. A rollback is followed by an incident review within two business days.

## Deployment windows

Routine production deployments run Tuesday through Thursday between 09:00 and 15:00 Central Time. Friday deployments require approval from the incident commander. Emergency security fixes may be deployed at any time with a second engineer reviewing the change.

