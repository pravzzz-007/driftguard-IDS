# DriftGuard — Phase 1: CICIDS2017 Dataset Inspection & Analysis Report

## 1. Dataset Location & Integrity
- **Dataset Directory:** `D:\Projects\Driftguard IDS\TrafficLabelling`
- **Total CSV Files:** 8
- **Total Records:** 3,119,345
- **Approximate Unique Records (64-bit hash):** 2,830,542
- **Schema Consistent Across All Files:** `True`
- **Columns per File:** 85

## 2. File Inventory & Chronological Ordering

| Order | File Name | Encoding | Rows | Size (MB) | Min Timestamp | Max Timestamp | Monotonic | Within-File Dups |
|---:|---|---|---:|---:|---|---|---|---:|
| 1 | `Monday-WorkingHours.pcap_ISCX.csv` | `utf-8` | 529,918 | 256.20 | 2017-07-03T01:00:01 | 2017-07-03T12:59:58 | `False` | 34 |
| 2 | `Tuesday-WorkingHours.pcap_ISCX.csv` | `utf-8` | 445,909 | 166.60 | 2017-07-04T01:00:00 | 2017-07-04T12:59:00 | `False` | 4 |
| 3 | `Wednesday-workingHours.pcap_ISCX.csv` | `utf-8` | 692,703 | 272.41 | 2017-07-05T01:00:00 | 2017-07-05T12:59:00 | `False` | 17 |
| 4 | `Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv` | `utf-8` | 288,602 | 103.69 | 2017-07-06T01:00:00 | 2017-07-06T05:04:00 | `True` | 142 |
| 5 | `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` | `cp1252` | 458,968 | 87.77 | 2017-07-06T08:59:00 | 2017-07-06T12:59:00 | `True` | 288,601 |
| 6 | `Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` | `utf-8` | 286,467 | 97.16 | 2017-07-07T01:00:00 | 2017-07-07T03:29:00 | `True` | 1 |
| 7 | `Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv` | `utf-8` | 225,745 | 91.65 | 2017-07-07T03:30:00 | 2017-07-07T05:02:00 | `True` | 2 |
| 8 | `Friday-WorkingHours-Morning.pcap_ISCX.csv` | `utf-8` | 191,033 | 71.89 | 2017-07-07T08:59:00 | 2017-07-07T12:59:00 | `True` | 2 |

## 3. Class Distribution & Imbalance Analysis
- **BENIGN:** 2,273,097 (72.87%)
- **Malicious (All Attacks):** 846,248 (27.13%)

| Label | Count | Percentage |
|---|---:|---:|
| `BENIGN` | 2,273,097 | 72.8710% |
| `<MISSING>` | 288,602 | 9.2520% |
| `DoS Hulk` | 231,073 | 7.4077% |
| `PortScan` | 158,930 | 5.0950% |
| `DDoS` | 128,027 | 4.1043% |
| `DoS GoldenEye` | 10,293 | 0.3300% |
| `FTP-Patator` | 7,938 | 0.2545% |
| `SSH-Patator` | 5,897 | 0.1890% |
| `DoS slowloris` | 5,796 | 0.1858% |
| `DoS Slowhttptest` | 5,499 | 0.1763% |
| `Bot` | 1,966 | 0.0630% |
| `Web Attack – Brute Force` | 1,507 | 0.0483% |
| `Web Attack – XSS` | 652 | 0.0209% |
| `Infiltration` | 36 | 0.0012% |
| `Web Attack – Sql Injection` | 21 | 0.0007% |
| `Heartbleed` | 11 | 0.0004% |

## 4. Data Quality Issues
### 4.1 Column Name Whitespace
- Files contain leading/trailing whitespace in column headers (e.g., ` Destination Port`, ` Label`). All pipeline stages must strip column names.

### 4.2 Missing Values (NaN)
- `Flow Bytes/s`: 289,960 missing values
- `Flow ID`: 288,602 missing values
- `Source IP`: 288,602 missing values
- `Source Port`: 288,602 missing values
- `Destination IP`: 288,602 missing values
- `Destination Port`: 288,602 missing values
- `Protocol`: 288,602 missing values
- `Timestamp`: 288,602 missing values
- `Flow Duration`: 288,602 missing values
- `Total Fwd Packets`: 288,602 missing values
- `Total Backward Packets`: 288,602 missing values
- `Total Length of Fwd Packets`: 288,602 missing values
- `Total Length of Bwd Packets`: 288,602 missing values
- `Fwd Packet Length Max`: 288,602 missing values
- `Fwd Packet Length Min`: 288,602 missing values
- `Fwd Packet Length Mean`: 288,602 missing values
- `Fwd Packet Length Std`: 288,602 missing values
- `Bwd Packet Length Max`: 288,602 missing values
- `Bwd Packet Length Min`: 288,602 missing values
- `Bwd Packet Length Mean`: 288,602 missing values
- `Bwd Packet Length Std`: 288,602 missing values
- `Flow Packets/s`: 288,602 missing values
- `Flow IAT Mean`: 288,602 missing values
- `Flow IAT Std`: 288,602 missing values
- `Flow IAT Max`: 288,602 missing values
- `Flow IAT Min`: 288,602 missing values
- `Fwd IAT Total`: 288,602 missing values
- `Fwd IAT Mean`: 288,602 missing values
- `Fwd IAT Std`: 288,602 missing values
- `Fwd IAT Max`: 288,602 missing values
- `Fwd IAT Min`: 288,602 missing values
- `Bwd IAT Total`: 288,602 missing values
- `Bwd IAT Mean`: 288,602 missing values
- `Bwd IAT Std`: 288,602 missing values
- `Bwd IAT Max`: 288,602 missing values
- `Bwd IAT Min`: 288,602 missing values
- `Fwd PSH Flags`: 288,602 missing values
- `Bwd PSH Flags`: 288,602 missing values
- `Fwd URG Flags`: 288,602 missing values
- `Bwd URG Flags`: 288,602 missing values
- `Fwd Header Length`: 288,602 missing values
- `Bwd Header Length`: 288,602 missing values
- `Fwd Packets/s`: 288,602 missing values
- `Bwd Packets/s`: 288,602 missing values
- `Min Packet Length`: 288,602 missing values
- `Max Packet Length`: 288,602 missing values
- `Packet Length Mean`: 288,602 missing values
- `Packet Length Std`: 288,602 missing values
- `Packet Length Variance`: 288,602 missing values
- `FIN Flag Count`: 288,602 missing values
- `SYN Flag Count`: 288,602 missing values
- `RST Flag Count`: 288,602 missing values
- `PSH Flag Count`: 288,602 missing values
- `ACK Flag Count`: 288,602 missing values
- `URG Flag Count`: 288,602 missing values
- `CWE Flag Count`: 288,602 missing values
- `ECE Flag Count`: 288,602 missing values
- `Down/Up Ratio`: 288,602 missing values
- `Average Packet Size`: 288,602 missing values
- `Avg Fwd Segment Size`: 288,602 missing values
- `Avg Bwd Segment Size`: 288,602 missing values
- `Fwd Header Length.1`: 288,602 missing values
- `Fwd Avg Bytes/Bulk`: 288,602 missing values
- `Fwd Avg Packets/Bulk`: 288,602 missing values
- `Fwd Avg Bulk Rate`: 288,602 missing values
- `Bwd Avg Bytes/Bulk`: 288,602 missing values
- `Bwd Avg Packets/Bulk`: 288,602 missing values
- `Bwd Avg Bulk Rate`: 288,602 missing values
- `Subflow Fwd Packets`: 288,602 missing values
- `Subflow Fwd Bytes`: 288,602 missing values
- `Subflow Bwd Packets`: 288,602 missing values
- `Subflow Bwd Bytes`: 288,602 missing values
- `Init_Win_bytes_forward`: 288,602 missing values
- `Init_Win_bytes_backward`: 288,602 missing values
- `act_data_pkt_fwd`: 288,602 missing values
- `min_seg_size_forward`: 288,602 missing values
- `Active Mean`: 288,602 missing values
- `Active Std`: 288,602 missing values
- `Active Max`: 288,602 missing values
- `Active Min`: 288,602 missing values
- `Idle Mean`: 288,602 missing values
- `Idle Std`: 288,602 missing values
- `Idle Max`: 288,602 missing values
- `Idle Min`: 288,602 missing values
- `Label`: 288,602 missing values

### 4.3 Infinite Values (+Inf / -Inf)
- `Flow Bytes/s`: 1,509 infinite values
- `Flow Packets/s`: 2,867 infinite values

### 4.4 Constant (Zero-Variance) Columns
- `Bwd Avg Bulk Rate` (constant value: 0.0)
- `Bwd Avg Bytes/Bulk` (constant value: 0.0)
- `Bwd Avg Packets/Bulk` (constant value: 0.0)
- `Bwd PSH Flags` (constant value: 0.0)
- `Bwd URG Flags` (constant value: 0.0)
- `Fwd Avg Bulk Rate` (constant value: 0.0)
- `Fwd Avg Bytes/Bulk` (constant value: 0.0)
- `Fwd Avg Packets/Bulk` (constant value: 0.0)

### 4.5 Columns Containing Negative Values
- `Bwd Header Length`: 22 negative entries (min=-1073741320.0)
- `Flow Bytes/s`: 85 negative entries (min=-261000000.0)
- `Flow Duration`: 115 negative entries (min=-13.0)
- `Flow IAT Max`: 115 negative entries (min=-13.0)
- `Flow IAT Mean`: 115 negative entries (min=-13.0)
- `Flow IAT Min`: 2,891 negative entries (min=-14.0)
- `Flow Packets/s`: 115 negative entries (min=-2000000.0)
- `Fwd Header Length`: 35 negative entries (min=-32212234632.0)
- `Fwd Header Length.1`: 35 negative entries (min=-32212234632.0)
- `Fwd IAT Min`: 17 negative entries (min=-12.0)
- `Init_Win_bytes_backward`: 1,441,552 negative entries (min=-1.0)
- `Init_Win_bytes_forward`: 1,001,189 negative entries (min=-1.0)
- `min_seg_size_forward`: 35 negative entries (min=-536870661.0)

## 5. Potential Data Leakage & Identifier Columns
| Column | Risk & Handling Recommendation |
|---|---|
| `Flow ID` | Unique flow identifier encoding IPs, ports, and protocol; memorizes specific flows. |
| `Source IP` | Host IP address; causes model to memorize lab attacker/victim IPs rather than traffic behavior. |
| `Source Port` | Ephemeral/service port; can act as a proxy for lab script behavior if not carefully justified. |
| `Destination IP` | Target IP address; leaks lab network topology and target servers. |
| `Destination Port` | Service port; useful domain signal (e.g., 80/443/22), but can overfit to lab services—evaluate with and without. |
| `Timestamp` | Exact capture time; must be preserved for chronological streaming/drift, NEVER used as an input feature (direct temporal leakage). |

## 6. Key Findings for Phase 2 & Phase 3
1. **Encoding:** `Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv` requires `cp1252`/`latin1` fallback due to non-UTF-8 characters in Web Attack labels.
2. **Chronological Stream:** Ordering files Monday → Tuesday → Wednesday → Thursday (Morning, Afternoon) → Friday (Morning, Afternoon) naturally yields a multi-day chronological stream with evolving attack types (concept drift).
3. **Leakage Prevention:** Drop `Flow ID`, `Source IP`, `Destination IP`, and exclude `Timestamp` from model features (use `Timestamp` solely for ordering and drift tracking).
4. **Class Imbalance:** Extreme imbalance (e.g., Heartbleed, Infiltration, Web Attacks are <0.1%). Use class-weighted models and macro/per-class Precision, Recall, F1, FPR, and Specificity.
