# Northstar Billing Guide

## Plans and invoicing

Northstar offers Starter, Growth, and Enterprise plans. Starter and Growth customers are billed monthly in advance. Enterprise contracts may use annual invoicing with net-30 payment terms. Usage overages appear on the following invoice.

## Refund policy

Duplicate charges are refunded in full after payment-provider confirmation. Service-credit requests must be submitted within 30 days of the affected incident. Credits are calculated from the impacted monthly subscription fee and are applied to a future invoice rather than paid in cash.

## Failed payments

The billing service retries failed card payments after one, three, and seven days. Account owners receive an email before each retry. After the final failed attempt, the workspace enters a 14-day read-only grace period before suspension. Enterprise accounts follow their contract-specific collection process.

## Currency precision

All monetary amounts are stored as integer minor units, such as cents, together with an ISO 4217 currency code. Floating-point values are prohibited in payment calculations. Idempotency keys are required for charge, refund, and invoice-finalization operations.

