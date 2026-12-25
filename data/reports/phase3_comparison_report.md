# DriftGuard — Phase 3: Concept Drift & Adaptive Learning Report

- **Warm-up Stream:** 333,707 flows (Monday, Tuesday, Wednesday)
- **Evaluation Stream (Prequential Predict→Evaluate→Learn):** 232,445 flows (Thursday, Friday, stride=5)
- **Throughput:** 1687.0 flows/sec (137.79s total)
- **Drift Events Detected:** 81 (Model Versions Saved: 82)

## 1. Static vs. Adaptive Performance (Identical Chronological Stream)

| Model | Accuracy | Precision | Recall | F1 (Attack) | F1 (Macro) | FPR | Specificity | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `adaptive_hat` | 0.8777 | 0.6737 | 0.9931 | 0.8028 | 0.8571 | 0.1609 | 0.8391 | 0.9520 |
| `static_random_forest` | 0.7557 | 0.8866 | 0.0293 | 0.0567 | 0.4582 | 0.0013 | 0.9987 | 0.7442 |
| `static_logistic_regression` | 0.7371 | 0.4737 | 0.4404 | 0.4564 | 0.6415 | 0.1637 | 0.8363 | 0.8185 |

## 2. Per-Attack Detection Rate (Adaptive HAT vs. Static RF)

| Traffic Label | Total Flows | Adaptive HAT Rate | Static RF Rate |
|---|---:|---:|---:|
| `BENIGN` | 174,183 | 0.8391 | 0.9987 |
| `Bot` | 402 | 0.4428 | 0.0000 |
| `DDoS` | 25,606 | 1.0000 | 0.0653 |
| `Infiltration` | 11 | 0.0000 | 0.0000 |
| `PortScan` | 31,784 | 0.9976 | 0.0009 |
| `Web Attack – Brute Force` | 322 | 0.7888 | 0.0124 |
| `Web Attack – Sql Injection` | 4 | 0.0000 | 0.0000 |
| `Web Attack – XSS` | 133 | 0.8722 | 0.0000 |

## 3. Sample Drift Events (First 15)

| ID | Position | Timestamp | File | Detector | Pre-Drift Err | Post-Drift Err | Recovery (samples) |
|---:|---:|---|---|---|---:|---:|---:|
| 1 | 3,871 | 2017-07-06 09:22:00 | `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` | `ADWIN` | 0.0220 | N/A | 50 |
| 2 | 18,015 | 2017-07-06 10:39:00 | `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` | `ADWIN` | 0.0380 | N/A | 50 |
| 3 | 23,935 | 2017-07-06 11:22:00 | `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` | `ADWIN` | 0.0000 | N/A | 50 |
| 4 | 24,771 | 2017-07-06 11:32:00 | `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` | `Page-Hinkley` | 0.0000 | N/A | 50 |
| 5 | 104,575 | 2017-07-07 10:09:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `ADWIN` | 0.0140 | N/A | 50 |
| 6 | 111,094 | 2017-07-07 10:30:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `Page-Hinkley` | 0.0220 | N/A | 50 |
| 7 | 111,423 | 2017-07-07 10:32:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `ADWIN` | 0.0260 | N/A | 50 |
| 8 | 113,119 | 2017-07-07 10:38:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `ADWIN` | 0.0720 | N/A | 313 |
| 9 | 114,367 | 2017-07-07 10:46:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `ADWIN` | 0.0780 | 0.0940 | 759 |
| 10 | 114,748 | 2017-07-07 10:51:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `Page-Hinkley` | 0.1200 | N/A | 378 |
| 11 | 115,423 | 2017-07-07 10:54:00 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `ADWIN` | 0.0180 | N/A | 50 |
| 12 | 138,591 | 2017-07-07 13:59:00 | `Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` | `ADWIN` | 0.0240 | N/A | 50 |
| 13 | 141,106 | 2017-07-07 14:14:00 | `Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` | `Page-Hinkley` | 0.0280 | N/A | 50 |
| 14 | 143,199 | 2017-07-07 14:25:00 | `Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` | `ADWIN` | 0.0000 | N/A | 50 |
| 15 | 147,583 | 2017-07-07 14:51:00 | `Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` | `ADWIN` | 0.0500 | N/A | 489 |
