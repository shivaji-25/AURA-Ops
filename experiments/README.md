# Experiments

This directory holds reproducible fault-injection scenarios and AIOps evaluation scripts.

## Structure

- `fault_injection/` — Scripts to inject controlled failures (e.g., latency spikes, HTTP 5xx bursts, container restarts, DB pool exhaustion) against `MyCineBook/` services.
- `evaluation/` — Scripts and reports measuring detection precision, recall, F1 score, MTTD (Mean Time to Detect), and RCA accuracy.
