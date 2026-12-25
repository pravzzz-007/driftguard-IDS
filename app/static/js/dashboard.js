let timelineChart = null;
let benignAttackChart = null;
let attackCategoryChart = null;
let autoReplayTimer = null;
let currentFilter = 'all';

async function fetchJSON(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function fmt(v) {
  return v !== null && v !== undefined ? Number(v).toFixed(4) : 'N/A';
}

async function loadOverview() {
  const data = await fetchJSON('/api/overview');
  const p3 = data.phase3_summary;
  const adap = p3.adaptive_hat || {};
  const rf = p3.static_random_forest || {};
  const lr = p3.static_logistic_regression || {};
  const rep = data.live_replay || {};

  document.getElementById('kpiAdapF1').textContent = fmt(adap.f1_attack);
  document.getElementById('kpiRfF1').textContent = fmt(rf.f1_attack);
  document.getElementById('kpiAdapRecall').textContent = fmt(adap.recall_attack);
  document.getElementById('kpiRfRecall').textContent = fmt(rf.recall_attack);
  document.getElementById('kpiVersion').textContent = rep.current_version || 'v1';
  document.getElementById('kpiVersionsTotal').textContent = data.model_versions_total;
  document.getElementById('kpiDrifts').textContent = data.drift_events_total;
  document.getElementById('kpiReplayCursor').textContent = `${rep.cursor}/${rep.total_replay_rows}`;
  document.getElementById('kpiDetectionsLogged').textContent = rep.detections_logged;
  document.getElementById('kpiThroughput').textContent = Number(p3.throughput_flows_per_sec || 0).toFixed(0);

  // Model comparison table
  const tbody = document.getElementById('modelComparisonBody');
  const rows = [
    ['Adaptive HAT (River)', adap],
    ['Static Random Forest', rf],
    ['Static Logistic Regression', lr],
  ];
  tbody.innerHTML = rows.map(([name, m]) => `
    <tr>
      <td class="fw-semibold">${name}</td>
      <td>${fmt(m.accuracy)}</td>
      <td>${fmt(m.precision_attack)}</td>
      <td>${fmt(m.recall_attack)}</td>
      <td class="fw-bold">${fmt(m.f1_attack)}</td>
      <td>${fmt(m.false_positive_rate)}</td>
      <td>${fmt(m.roc_auc)}</td>
    </tr>
  `).join('');

  // Benign vs Attack Doughnut
  const baCtx = document.getElementById('benignAttackChart').getContext('2d');
  if (benignAttackChart) benignAttackChart.destroy();
  benignAttackChart = new Chart(baCtx, {
    type: 'doughnut',
    data: {
      labels: ['BENIGN', 'Malicious (Attacks)'],
      datasets: [{
        data: [adap.benign_count || 0, adap.attack_count || 0],
        backgroundColor: ['#0ea5e9', '#ef4444'],
        borderWidth: 0,
      }]
    },
    options: { plugins: { legend: { position: 'bottom', labels: { color: '#cbd5e1' } } } }
  });

  // Per-attack category chart
  const dist = (data.attack_distribution || []).filter(d => d.label !== 'BENIGN');
  const acCtx = document.getElementById('attackCategoryChart').getContext('2d');
  if (attackCategoryChart) attackCategoryChart.destroy();
  attackCategoryChart = new Chart(acCtx, {
    type: 'bar',
    data: {
      labels: dist.map(d => d.label),
      datasets: [{
        label: 'Adaptive HAT Detection Rate',
        data: dist.map(d => d.adaptive_rate),
        backgroundColor: '#38bdf8',
      }]
    },
    options: {
      indexAxis: 'y',
      scales: {
        x: { min: 0, max: 1, ticks: { color: '#94a3b8' } },
        y: { ticks: { color: '#cbd5e1' } }
      },
      plugins: { legend: { labels: { color: '#cbd5e1' } } }
    }
  });
}

async function loadTimeline() {
  const data = await fetchJSON('/api/timeline');
  const tl = data.timeline || [];
  const ctx = document.getElementById('timelineChart').getContext('2d');
  if (timelineChart) timelineChart.destroy();
  timelineChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: tl.map(r => r.position),
      datasets: [
        { label: 'Adaptive HAT F1', data: tl.map(r => r.adaptive_f1), borderColor: '#38bdf8', tension: 0.2, pointRadius: 0 },
        { label: 'Static RF F1', data: tl.map(r => r.static_rf_f1), borderColor: '#ef4444', borderDash: [5, 5], tension: 0.2, pointRadius: 0 },
        { label: 'Static LR F1', data: tl.map(r => r.static_lr_f1), borderColor: '#f59e0b', borderDash: [2, 2], tension: 0.2, pointRadius: 0 },
      ]
    },
    options: {
      scales: {
        x: { ticks: { color: '#94a3b8', maxTicksLimit: 10 }, title: { display: true, text: 'Stream Position (Flows)', color: '#94a3b8' } },
        y: { min: 0, max: 1.05, ticks: { color: '#94a3b8' }, title: { display: true, text: 'F1-Score', color: '#94a3b8' } }
      },
      plugins: { legend: { labels: { color: '#cbd5e1' } } }
    }
  });
}

async function loadDriftAndVersions() {
  const [dData, vData] = await Promise.all([
    fetchJSON('/api/drift-events?limit=60'),
    fetchJSON('/api/model-versions?limit=60'),
  ]);
  document.getElementById('driftEventsBody').innerHTML = (dData.events || []).map(e => `
    <tr>
      <td>${e.id}</td>
      <td>${e.position}</td>
      <td><span class="badge bg-warning-subtle text-warning">${e.detector}</span></td>
      <td class="small">${e.timestamp}</td>
      <td>${fmt(e.pre_drift_error_rate)}</td>
      <td>${e.recovery_samples ?? 'N/A'}</td>
      <td><span class="badge bg-secondary-subtle text-light">${e.source}</span></td>
    </tr>
  `).join('');

  document.getElementById('modelVersionsBody').innerHTML = (vData.versions || []).map(v => `
    <tr>
      <td class="fw-bold text-info">${v.version}</td>
      <td>${v.position}</td>
      <td class="small">${v.trigger}</td>
      <td>${v.accuracy !== null ? fmt(v.accuracy) : 'N/A'}</td>
      <td>${v.f1_attack !== null ? fmt(v.f1_attack) : 'N/A'}</td>
      <td><span class="badge bg-secondary-subtle text-light">${v.source}</span></td>
    </tr>
  `).join('');
}

async function loadDetections(filter = currentFilter, btn = null) {
  currentFilter = filter;
  if (btn) {
    btn.parentElement.querySelectorAll('button').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
  }
  const data = await fetchJSON(`/api/detections?limit=50&filter=${filter}`);
  const rows = data.detections || [];
  const tbody = document.getElementById('detectionsBody');
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="text-center text-secondary py-4">No detections logged yet. Click "Step Replay (+50 Flows)" above.</td></tr>';
    return;
  }
  tbody.innerHTML = rows.map(r => {
    const trueBadge = r.true_binary === 1
      ? `<span class="badge bg-danger">${r.true_label}</span>`
      : `<span class="badge bg-success-subtle text-success">BENIGN</span>`;
    const adapBadge = r.adaptive_pred === 1
      ? `<span class="badge bg-danger-subtle text-danger">ATTACK (${r.adaptive_prob})</span>`
      : `<span class="badge bg-success-subtle text-success">BENIGN (${r.adaptive_prob})</span>`;
    const rfBadge = r.static_rf_pred === 1
      ? `<span class="badge bg-danger-subtle text-danger">ATTACK (${r.static_rf_prob})</span>`
      : `<span class="badge bg-success-subtle text-success">BENIGN (${r.static_rf_prob})</span>`;
    return `
      <tr>
        <td>${r.position}</td>
        <td class="small">${r.timestamp}</td>
        <td class="small text-secondary">${r.source_file}</td>
        <td class="small">${r.src_ip} &rarr; ${r.dst_ip}:${r.dst_port}</td>
        <td>${trueBadge}</td>
        <td>${adapBadge}</td>
        <td>${rfBadge}</td>
      </tr>
    `;
  }).join('');
}

async function loadExperiments() {
  const data = await fetchJSON('/api/experiments');
  document.getElementById('experimentsBody').innerHTML = (data.scenarios || []).map(s => {
    const ad = s.models.adaptive_hat;
    const rf = s.models.static_random_forest;
    return `
      <tr>
        <td class="fw-semibold">${s.name}</td>
        <td><span class="badge ${s.origin_type === 'real_dataset' ? 'bg-info-subtle text-info' : 'bg-warning-subtle text-warning'}">${s.origin_type}</span></td>
        <td>${s.total_samples.toLocaleString()}</td>
        <td class="fw-bold text-info">${fmt(ad.f1_attack)}</td>
        <td class="text-danger">${fmt(rf.f1_attack)}</td>
        <td>${fmt(ad.false_positive_rate)}</td>
        <td>${s.drift_detection_delay_samples ?? 'N/A'}</td>
        <td>${s.recovery_time_samples ?? 'N/A'}</td>
        <td>${Number(s.throughput_flows_per_sec).toFixed(1)}/s</td>
      </tr>
    `;
  }).join('');
}

async function stepReplay() {
  const res = await fetchJSON('/api/replay/step', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ batch_size: 50 }),
  });
  if (res.new_drifts && res.new_drifts.length > 0) {
    const ev = res.new_drifts[0];
    document.getElementById('driftAlertText').textContent =
      `Drift Detected by ${ev.detector} at pos ${ev.position} (${ev.file_name}) — Upgraded to ${ev.new_version}!`;
    document.getElementById('driftAlertBanner').classList.remove('d-none');
    document.getElementById('driftAlertBanner').classList.add('d-flex');
  }
  await Promise.all([loadOverview(), loadDriftAndVersions(), loadDetections(currentFilter)]);
}

document.getElementById('btnStepReplay').addEventListener('click', stepReplay);

document.getElementById('btnAutoReplay').addEventListener('click', function () {
  if (autoReplayTimer) {
    clearInterval(autoReplayTimer);
    autoReplayTimer = null;
    this.innerHTML = '<i class="bi bi-fast-forward-fill me-1"></i>Auto-Replay';
    this.classList.replace('btn-danger', 'btn-outline-info');
  } else {
    stepReplay();
    autoReplayTimer = setInterval(stepReplay, 2000);
    this.innerHTML = '<i class="bi bi-stop-fill me-1"></i>Stop Auto-Replay';
    this.classList.replace('btn-outline-info', 'btn-danger');
  }
});

document.getElementById('btnResetReplay').addEventListener('click', async () => {
  if (autoReplayTimer) {
    clearInterval(autoReplayTimer);
    autoReplayTimer = null;
  }
  await fetchJSON('/api/replay/reset', { method: 'POST' });
  await Promise.all([loadOverview(), loadDriftAndVersions(), loadDetections(currentFilter)]);
});

// Initial load
(async () => {
  await Promise.all([loadOverview(), loadTimeline(), loadDriftAndVersions(), loadDetections(), loadExperiments()]);
})();
