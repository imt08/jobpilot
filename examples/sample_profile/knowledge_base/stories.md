# Stories

## Refunds in 4 hours instead of 3 days
- Situation: merchants complained refunds took ~3 days; support tickets piling up.
- Task: own a rewrite of the refunds flow.
- Action: built a Go service with a state machine per refund, async bank calls via SQS, daily recon via Kafka.
- Result: average refund time 4 hours; refund-related tickets down 60%.

## Zero-downtime Kubernetes migration
- Situation: 14 services on hand-managed EC2, slow deploys, frequent drift.
- Task: lead migration to EKS without downtime.
- Action: blue/green per service, shared Helm charts, traffic shifting via ALB weights.
- Result: all 14 moved in 10 weeks, no customer-facing downtime, deploys 3x faster.

## Duplicate payouts eliminated
- Situation: ~30 duplicate payouts/month from client retries.
- Action: idempotency keys stored in PostgreSQL with unique constraints.
- Result: zero duplicates since launch.
