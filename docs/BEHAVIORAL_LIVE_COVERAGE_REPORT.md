# AURA-Ops Behavioral Live Coverage Report (Phase 12C-07)

## Coverage Comparison: Development DB vs. Isolated Test Environment

| Metric | Phase 12C-06 (Dev DB `cinebook_*`) | Phase 12C-07 (Isolated `aura_test_cinebook_*` + Live Gateway) |
|---|---|---|
| **Total Registered Invariants** | `11` | `11` |
| **Conclusive Live Evaluations** | `1` (`INV-06` only) | `9` (`INV-01, 02, 03, 04, 06, 08, 09, 10, 11`) |
| **Conclusive Live Coverage** | `9.09%` (`1/11`) | **`81.82%` (`9/11`)** |
| **Passed** | `1` | `9` |
| **Failed (Positive Baseline)** | `0` | `0` (false positive rate: `0.00%`) |
| **Insufficient Evidence** | `10` (`90.91%`) | `2` (`18.18%`: `INV-05`, `INV-07`) |
| **Pass Rate (`Passed / Conclusive`)** | `100.0%` (`1/1`) | `100.0%` (`9/9`) |
| **Evaluation Latency (11 invariants)** | `2416.08 ms` | `837.80 ms` |

## Honest Remaining Evidence Gaps (`2 / 11`)
- **`INV-05` (`booking-service`):** `cinebook_booking.booking` schema has no `cancelled_at` column and `BookingService.cancel()` logs no cancellation timestamp. Remains `INSUFFICIENT_EVIDENCE`.
- **`INV-07` (`auth-service`):** `v_inv07_inactive_owner_ids` confirms `1` inactive owner (`is_active=0`), but proving `jwt_issued=False` requires `auth-service` JWT issuance log correlation. Remains `INSUFFICIENT_EVIDENCE`.

## Reconciled `INV-11` Definition
- Confirmed in `backend/app/invariants/definitions.py:317-351`: `INV-11` is **Screen Layout Total Seat Count & Valid Seat Categories** (`v_inv11_screen_layout_integrity`), while `baseline_note` separately documents the `BookingServiceClient` count-key bug. No unintended change in invariant meaning.
