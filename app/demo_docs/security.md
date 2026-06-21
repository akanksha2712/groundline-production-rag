# Northstar Security Standard

## Access control

Production access uses single sign-on and phishing-resistant multi-factor authentication. Engineers receive least-privilege roles for a maximum of eight hours through the access broker. Shared accounts are prohibited. Access reviews occur quarterly and are owned by the security operations team.

## Secrets

API keys, database passwords, and signing keys must be stored in the managed secrets vault. Secrets must never appear in source control, application logs, screenshots, or support tickets. Production secrets rotate every 90 days and immediately after suspected exposure.

## Data retention

Customer audit events are retained for 400 days. Application request logs are retained for 30 days, with sensitive fields redacted before storage. Support exports expire automatically after seven days. Deletion jobs produce an immutable audit event.

## Security incidents

Suspected credential exposure is classified as SEV-1 until investigation proves otherwise. Revoke the credential first, preserve relevant audit evidence, notify the security incident commander, and only then issue a replacement credential.

