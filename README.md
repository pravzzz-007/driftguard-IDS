# DriftGuard — Adaptive Network Intrusion Detection & Concept Drift System

DriftGuard is a research-oriented Network Intrusion Detection System (IDS) built on **CICIDS2017** that detects and adapts to **Concept Drift** in chronological network traffic streams using **Scikit-learn**, **River** (`HoeffdingAdaptiveTreeClassifier`, `ADWIN`, `Page-Hinkley`), **Flask**, **SQLite**, and **Chart.js**.

> **Research Integrity Notice:** All dashboard replay and evaluation modes operate on **chronological CICIDS2017 dataset replay** — not live NIC packet capture.

## Key Research Findings
1. **Static IDS Collapse Under Drift:** A Random Forest achieving `0.9954` F1 on a stratified 80/20 split collapses to **`0.0293` Recall (`0.0567` F1)** when trained on Monday–Wednesday and evaluated on Thursday–Friday's unseen attack families (`Bot`, `Infiltration`, `PortScan`, `DDoS`, `Web Attacks`).
2. **Adaptive Recovery:** Under strict prequential evaluation (`Predict → Evaluate → Learn`) on 232,445 chronological Thu–Fri flows, DriftGuard's cost-sensitive Adaptive HAT + ADWIN/Page-Hinkley achieves **`0.9931` Recall, `0.8028` F1, and `0.9520` ROC-AUC** (`1,687 flows/sec` on CPU).

## Quick Start
```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run unit & integration tests (all phases)
python -m unittest discover -s tests -v

# 3. Launch production WSGI dashboard (Waitress)
python main.py --mode serve --port 5000
```
Open `http://127.0.0.1:5000` in your browser.

## Pipeline CLI Modes
- `python dataset_inspection.py` & `python dataset_analysis.py` — Phase 1 dataset audit
- `python main.py --mode train-static` — Phase 2 Static RF & LR baselines
- `python main.py --mode run-adaptive` — Phase 3 Prequential Adaptive IDS vs. Static comparison
- `python main.py --mode run-experiments` — Phase 4 5 controlled drift scenarios + 6 figures
- `python main.py --mode serve` — Phase 5 Flask + SQLite + Chart.js dashboard
