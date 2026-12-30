# Futurescape — Incident Response Plan

## 1. Severity Levels
- **SEV-1 (Critical):** Suspected cross-tenant data exposure, credential/secret leak, active RCE/sandbox escape, or total outage.
- **SEV-2 (High):** Simulation engine returning invalid math, auth/RBAC regression, failed backups, or sustained elevated error rate.
- **SEV-3 (Medium):** Single-tenant job queue delay, export failure, or non-critical UI defect.

## 2. Response Workflow
1. **Detect & Triage:** Correlate alerts using `X-Correlation-Id` headers and `audit_events` / `copilot_logs`.
2. **Contain:**
   - Suspected token/key compromise: increment user `token_version`, revoke API keys, rotate `JWT_SECRET_KEY`.
   - Suspected worker abuse: pause queue dispatch and stop compromised worker container.
   - Suspected webhook abuse: deactivate offending `webhook_endpoints` row.
3. **Eradicate & Recover:** Patch root cause, add regression test in `apps/api/tests/`, deploy cleanly, and verify restore integrity if data was affected.
4. **Communicate:** Notify affected organization Owners/Admins honestly with timeline, scope, and mitigation steps.
5. **Postmortem:** Produce blameless root-cause analysis within 5 business days and update `SECURITY_THREAT_MODEL.md`.
