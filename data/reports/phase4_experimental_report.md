# DriftGuard — Phase 4: Controlled Experimental Evaluation

- **Random Seed:** `42`
- **Note:** Scenarios explicitly distinguish `real_dataset` observations from `simulated_drift` perturbations.

## Scenario Summary (Adaptive HAT vs. Static RF)

| Scenario | Origin | Samples | Adaptive F1 | Static RF F1 | Adaptive FPR | Static RF FPR | Drift Events | Delay (samples) | Recovery (samples) | Throughput (flows/s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `1_stable_traffic` | `real_dataset` | 15,000 | 0.9039 | 0.9964 | 0.0216 | 0.0008 | 6 | N/A | N/A | 1557.7 |
| `2_abrupt_drift` | `real_dataset` | 20,000 | 0.9746 | 0.3151 | 0.0132 | 0.0011 | 6 | 3839 | 50 | 1544.1 |
| `3_gradual_drift` | `simulated_drift` | 23,000 | 0.8835 | 0.9825 | 0.0084 | 0.0010 | 5 | 9239 | 50 | 1676.7 |
| `4_attack_distribution_shift` | `real_dataset` | 24,000 | 0.6526 | 0.7558 | 0.0051 | 0.0012 | 4 | 1057 | 50 | 1953.3 |
| `5_normal_behaviour_shift` | `simulated_drift` | 18,000 | 0.9544 | 0.9980 | 0.0085 | 0.0003 | 5 | 2495 | 50 | 1750.0 |
