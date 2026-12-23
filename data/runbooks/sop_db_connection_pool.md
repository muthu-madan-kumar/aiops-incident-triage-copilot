# SOP-OPS-104: Checkout API Database Connection Pool Exhaustion

## 1. Symptoms & Detection Signatures
- Elevated HTTP 504 Gateway Timeout at ingress (em-dispatcher or Azure Front Door) while external payment gateways remain healthy.
- Application logs containing SQLAlchemyQueuePoolTimeout or connection timed out against zure-sql-orders.
- Often triggered by a recent deployment introducing long-running synchronous calls inside an active DB transaction block.

## 2. Diagnostic Verification Steps
1. Query checkout-api logs for QueuePool or cquire_lock errors.
2. Check check_recent_deployments for checkout-api within the last 60 minutes.
3. Verify payment-gateway-adapter latency to rule out third-party PSP degradation.

## 3. Remediation & Mitigation Protocol
- **Immediate Mitigation (MTTR < 10 mins):** Roll back the offending deployment via GitLab CI (git revert / Helm rollback to previous stable tag) OR increase DB_POOL_SIZE to 60 and DB_MAX_OVERFLOW to 20 via Azure App Configuration if rollback is blocked.
- **Post-Incident Action:** Refactor external/lock calls outside the SQL transaction scope and add pool saturation Prometheus alerts at 80% utilization.
