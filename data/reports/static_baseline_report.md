# DriftGuard — Phase 2: Static IDS Baseline Report

- **Selected Features (40):** `Protocol, Flow Duration, Total Fwd Packets, Total Backward Packets, Total Length of Fwd Packets, Total Length of Bwd Packets, Fwd Packet Length Max, Fwd Packet Length Min, Fwd Packet Length Mean, Fwd Packet Length Std` ... (see JSON for full list)

## 1. Stratified 80/20 Holdout (In-Distribution Static Capacity)

| Model | Accuracy | Precision | Recall | F1 (Attack) | F1 (Macro) | FPR | Specificity | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `logistic_regression` | 0.8630 | 0.6105 | 0.9570 | 0.7455 | 0.8259 | 0.1619 | 0.8381 | 0.9513 |
| `random_forest` | 0.9981 | 0.9935 | 0.9974 | 0.9954 | 0.9971 | 0.0017 | 0.9983 | 0.9999 |

## 2. Temporal Holdout (Train: Mon–Wed, Test: Full Thu–Fri Stream)
_Evaluated on all valid Thursday & Friday flows to measure static performance under real concept drift._

| Model | Accuracy | Precision | Recall | F1 (Attack) | F1 (Macro) | FPR | Specificity | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `logistic_regression` | 0.7371 | 0.4734 | 0.4405 | 0.4564 | 0.6415 | 0.1637 | 0.8363 | 0.8184 |
| `random_forest` | 0.7559 | 0.8848 | 0.0293 | 0.0567 | 0.4582 | 0.0013 | 0.9987 | 0.7438 |

### Temporal Holdout — Per-Attack Detection Rate (Random Forest)

| Traffic Label | Total Flows | Predicted Attack | Detection Rate / Specificity |
|---|---:|---:|---:|
| `BENIGN` | 871,074 | 1,110 | 0.9987 |
| `Bot` | 1,966 | 0 | 0.0000 |
| `DDoS` | 128,027 | 8,390 | 0.0655 |
| `Infiltration` | 36 | 0 | 0.0000 |
| `PortScan` | 158,930 | 117 | 0.0007 |
| `Web Attack – Brute Force` | 1,507 | 13 | 0.0086 |
| `Web Attack – Sql Injection` | 21 | 2 | 0.0952 |
| `Web Attack – XSS` | 652 | 3 | 0.0046 |
