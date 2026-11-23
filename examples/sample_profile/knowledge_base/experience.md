# Experience

## PayStream Technologies - Software Engineer II (Jul 2023 - Present), Bengaluru
- What the company does: payment gateway for Indian SMBs (UPI, cards, netbanking), ~400 employees.
- Achievements:
  - Built the refunds service in Go handling 1.2M refunds/month; cut average refund time from 3 days to 4 hours.
  - Moved reconciliation jobs from cron scripts to Kafka consumers, reducing mismatches by 70%.
  - Led migration of 14 services from EC2 to Kubernetes (EKS) with zero downtime.
  - Designed idempotency keys for the payouts API, eliminating duplicate payouts (previously ~30/month).
  - Built a UPI webhook retry system with exponential backoff and a dead-letter queue on SQS.
  - Wrote the team's incident runbooks; reduced mean time to recovery from 50 to 18 minutes.
  - Mentored 2 junior engineers; ran the team's on-call rotation.
- Tech: Go, PostgreSQL, Kafka, Redis, AWS (EKS, SQS, RDS), gRPC, Prometheus, Grafana, Terraform (basic)

## CartNest - Software Engineer (Jun 2022 - Jun 2023), Bengaluru
- What the company does: e-commerce marketplace for home goods (Series B).
- Achievements:
  - Wrote order-tracking APIs in Python/FastAPI serving 3k requests/second at p99 < 120 ms.
  - Added Redis caching to catalog reads, lowering PostgreSQL load by 45%.
  - Built CI pipelines with GitHub Actions, cutting deploy time from 25 to 8 minutes.
  - Built an internal admin tool in React + FastAPI used by 40 ops staff.
- Tech: Python, FastAPI, PostgreSQL, Redis, Docker, GitHub Actions, basic React
