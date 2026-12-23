# SOP-OPS-209: AEM Dispatcher Cache Invalidation Storm & Origin CPU Surge

## 1. Symptoms & Detection Signatures
- Sudden drop in CDN/Dispatcher cache hit ratio (< 40%) accompanied by em-publish-cluster CPU > 85%.
- Dispatcher logs showing root .stat file invalidation (depth 0) triggered by bulk translation syncs (e.g., GlobalLink connector).

## 2. Diagnostic Verification Steps
1. Inspect em-dispatcher logs for .stat invalidation events.
2. Check recent deployments or connector jobs for em-dispatcher.

## 3. Remediation & Mitigation Protocol
- **Immediate Mitigation:** Pause automated GlobalLink translation activation queues and set statfileslevel to 3 in Dispatcher farm configuration so localized updates only invalidate country/language subtrees.
- **Cache Warmup:** Trigger the pre-warm crawler script on top 500 catalog SKUs before resuming translation publish jobs.
