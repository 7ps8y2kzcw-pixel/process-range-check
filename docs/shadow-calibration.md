# Shadow calibration notes

Shadow-only validation on one Linux VM. No actuation.

Pre-registered gates: false hard failures 0 in clean envelope, missed labelled
hard faults 0, validator latency p95 < 5 ms and p99 < 50 ms.

Channels: cpu_busy_pct advisory 0-90, memory_available_pct hard 2-100,
pressure_flow_score hard 0-1 where score = max(psi_memory_some_avg10/5,
swapin_pages_per_sec/100), validator_latency_ms advisory 0-50.
Major page fault rate is recorded as auxiliary only: in earlier iterations it
spiked (59-289/s) while PSI memory and swap-in stayed near zero, causing
false hard failures.

Iteration results (160 clean samples: idle, 2-core CPU burst, 64 MB memory
burst, combined burst; plus 40 exhaustion samples at 256 MB):
- Iteration 1: 39/160 false hard failures; 256 MB burst genuinely breached
  the memory floor (available min 1.54%), so it was relabelled exhaustion,
  not clean. Thresholds were not moved.
- Iteration 2: 4/160 false hard failures, all from major-fault spikes with
  PSI/swap-in near zero.
- Iteration 3: 0/160 false hard failures, 0/5 missed labelled hard faults,
  latency p95 0.20 ms, p99 0.97 ms, max 36.8 ms. Exhaustion envelope
  detected 37/40 samples as fail, memory available min 1.49%.

Limits: one VM, minutes of data, thresholds provisional, swap-in never
observed above zero, no safety claim. Review requested on metric choice,
gate honesty, and what evidence would falsify this calibration.
