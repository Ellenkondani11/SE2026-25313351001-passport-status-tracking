# Debug Log and Maintenance — PassTrack (PASTNS)

- **Token:** `EK01-HAZY-VM26`
- **Student:** Ellen Kondani (`25313351001`)
- **Version:** `v0.95`
- **Date:** 2026-11-23

## 1. Defects found and fixed (v0.7-asbuilt -> v0.95)
1. **Resume from `on_hold` omitted SMS** (Corrective). Cause: `application_detail` resume branch updated stage but did not call `notify_stage`. Fix: route through `transition_application_stage`, which publishes `StageChangedEvent` and `SmsChannelObserver` dispatches SMS.
2. **IP-wide lookup enumeration unthrottled** (Corrective). Cause: rate limit scoped only to `(national_id_hash, ip)`. Fix: added per-IP failure count across all identifiers in `core/lookup.py:_rate_limited`.
3. **`public_status` ignored `verified_status_at` TTL** (Corrective). Cause: only compared `verified_status_code`. Fix: parse and enforce 15-minute TTL, clearing expired session keys.
4. **Duplicate SMS on repeated triggers** (Corrective). Cause: no deduplication guard. Fix: added `Notification.idempotency_key` (unique, nullable) and early return in `notify()`.
5. **`AuditLog` lacked tamper evidence** (Preventive). Cause: ORM immutability only. Fix: SHA-256 hash chain (`prev_hash`/`entry_hash`) via `core/audit_chain.py`, `verify_audit_chain()`, and `verify_audit` command.
6. **`send_pending` retried immediately without backoff** (Corrective). Cause: no `retry_count`/`next_retry_at`. Fix: exponential backoff `2^(n-1)` minutes and filtering in `send_pending`.
7. **SQLite/session contention under load** (Adaptive/Preventive). Cause: single-threaded dev server + session writes on every request. Fix: WAL mode, indexes, `SESSION_SAVE_EVERY_REQUEST=False`, session touch only for authenticated users.

### Program slicing (examples)
- **Defect 1 (resume SMS)**: slice included `application_detail` resume branch, `notify_stage`, `notify`, `Stage.notify`. Eliminated the missing call by unifying through `transition_application_stage`.
- **Defect 5 (audit tamper)**: slice included `AuditLog.save`, `AuditLog.delete`, `audit()`, and all `AuditLog.objects.create` call sites. Added hash computation at creation only.

## 2. Boehm maintenance model / IEEE 1219 types
- **Corrective:** defects 1, 2, 3, 4, 6.
- **Adaptive:** defect 7 (load/performance environment).
- **Perfective:** channel consistency, dispatcher refactor, UI handler split.
- **Preventive:** hash-chained audit log, idempotency keys, rate limits, WAL/indexes.

## 3. Live git bisect check
- **Target defect:** Missing SHA-256 hash chain on AuditLog (present at v0.7-asbuilt).
- **Bisect log:**
```text
# defect-fixed: [2f1666d80bd3c8cf4cde8b420a82feb091caef11] docs(maintenance): record complete git bisect verification
# defect-present: [e2e27bdeff4b6675e3edb4a1bfdb358ccac65a67] Expand README with comprehensive project context
git bisect start '--term-old=defect-present' '--term-new=defect-fixed' 'HEAD' 'v0.7-asbuilt'
# defect-fixed: [0c2f661613ca443f9144b1018ebeb4abcbdee3e1] docs(design): add CI workflow, ADRs, FTR, reengineering report, and 500-user load test
git bisect defect-fixed 0c2f661613ca443f9144b1018ebeb4abcbdee3e1
# defect-present: [fedbcc2978d494e07f4f129d677c8bc247e87cda] docs: establish v0.8 requirements baseline (SRS, Gherkin, KAOS, RTM)
git bisect defect-present fedbcc2978d494e07f4f129d677c8bc247e87cda
# defect-fixed: [926dddcd3245d43464258216452a420af68d89f2] feat(channels): add Strategy/Observer/Template Method sync, backoff retries, and hotspot refactoring
git bisect defect-fixed 926dddcd3245d43464258216452a420af68d89f2
# defect-fixed: [28368cdc7c41436c36f0247f7f9c72fed4a6416f] feat(security): add DOB/OTP private lookup, IP throttling, and hash-chained audit log
git bisect defect-fixed 28368cdc7c41436c36f0247f7f9c72fed4a6416f
# first defect-fixed commit: [28368cdc7c41436c36f0247f7f9c72fed4a6416f] feat(security): add DOB/OTP private lookup, IP throttling, and hash-chained audit log
```
- **Bisect result:**
```text
 create mode 100644 core/audit_chain.py
 create mode 100644 core/lookup.py
 create mode 100644 core/management/commands/__pycache__/verify_audit.cpython-312.pyc
 create mode 100644 core/management/commands/verify_audit.py
 create mode 100644 core/migrations/0003_applicant_date_of_birth_auditlog_entry_hash_and_more.py
 create mode 100644 core/migrations/__pycache__/0003_applicant_date_of_birth_auditlog_entry_hash_and_more.cpython-312.pyc
 create mode 100644 tests/test_signature_challenge.py
bisect found first bad commit
```


Footer: Token `EK01-HAZY-VM26` | Student `25313351001`
d2ff5fc (HEAD -> develop) fix(ci): clear complexity/flake8 gates, add WAL/indexes, and complete engineering docs
2d67569 (origin/develop) fix(ci): clear complexity/flake8 gates, add WAL/indexes, and complete engineering docs
0c2f661 docs(design): add CI workflow, ADRs, FTR, reengineering report, and 500-user load test
a03cd97 docs(design): add CI workflow, ADRs, FTR, reengineering report, and 500-user load test
926dddc (tag: v0.9) feat(channels): add Strategy/Observer/Template Method sync, backoff retries, and hotspot refactoring
28368cd feat(security): add DOB/OTP private lookup, IP throttling, and hash-chained audit log
fedbcc2 (tag: v0.8) docs: establish v0.8 requirements baseline (SRS, Gherkin, KAOS, RTM)
b350400 tests: add 18 pre-change characterisation tests and baseline report
698bf8e Add generated Python cache files and test coverage report
e2e27bd (tag: v0.7-asbuilt, main) Expand README with comprehensive project context
3e7f1fe Initial commit2
1ae0f35 Initial commit

Footer: Token EK01-HAZY-VM26 | Student 25313351001
