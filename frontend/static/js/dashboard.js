// ===== DASHBOARD JS =====
let currentUser = null;

document.addEventListener('DOMContentLoaded', async () => {
  const authStatus = await checkAuthStatus();
  if (!authStatus) { window.location.href = '/login'; return; }

  currentUser = authStatus;
  const name = authStatus.username || 'User';
  const uDisplay = document.getElementById('userDisplay');
  const sideUser = document.getElementById('sidebarUsername');
  if (uDisplay) uDisplay.textContent = `Hi, ${name}`;
  if (sideUser) sideUser.textContent = name;

  const accInfo = document.getElementById('accountInfo');
  if (accInfo) accInfo.textContent = `Logged in as: ${authStatus.email || name}`;

  setupTabSwitching();
  setupFileUpload();
  setupGradCamToggle();
  setupRefreshButton();
  setupPasswordChange();
  setupPreferences();
  loadDetectionHistory();
  loadStatistics();
});

// ===== TAB SWITCHING =====
function setupTabSwitching() {
  document.querySelectorAll('.menu-item').forEach(item => {
    item.addEventListener('click', () => {
      const tab = item.getAttribute('data-tab');
      switchTab(tab);
    });
  });
}

function switchTab(tabName) {
  document.querySelectorAll('.menu-item').forEach(m => m.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  const activeBtn = document.querySelector(`.menu-item[data-tab="${tabName}"]`);
  if (activeBtn) activeBtn.classList.add('active');
  const activeTab = document.getElementById(tabName);
  if (activeTab) activeTab.classList.add('active');
  if (tabName === 'results') loadDetectionHistory();
  if (tabName === 'stats') loadStatistics(true);
}
window.switchTab = switchTab;

// ===== FILE UPLOAD =====
function setupFileUpload() {
  const zone = document.getElementById('uploadArea');
  const input = document.getElementById('fileInput');
  if (!zone || !input) return;

  zone.addEventListener('dragover', (e) => { e.preventDefault(); zone.classList.add('dragover'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
  zone.addEventListener('drop', (e) => {
    e.preventDefault(); zone.classList.remove('dragover');
    if (e.dataTransfer.files[0]) handleFileUpload(e.dataTransfer.files[0]);
  });
  zone.addEventListener('click', () => input.click());
  input.addEventListener('change', (e) => {
    if (e.target.files[0]) handleFileUpload(e.target.files[0]);
  });
}

async function handleFileUpload(file) {
  const allowed = ['image/jpeg','image/png','image/gif','image/bmp'];
  if (!allowed.includes(file.type)) { showToast('error','Please upload JPEG, PNG, GIF or BMP'); return; }
  if (file.size > 16 * 1024 * 1024) { showToast('error','File exceeds 16MB limit'); return; }

  const status = document.getElementById('uploadStatus');
  const resultCard = document.getElementById('detectionResult');
  status.className = 'upload-status loading';
  status.textContent = 'Analyzing image with ViT model...';
  resultCard.classList.remove('show');

  try {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/detection/upload', { method:'POST', body:fd, credentials:'include' });
    const data = await res.json();

    if (res.ok) {
      status.className = 'upload-status success';
      status.textContent = 'Analysis complete!';
      displayDetectionResult(data, file);
      document.getElementById('fileInput').value = '';
      loadDetectionHistory();
      showToast('success','Detection complete!');
      setTimeout(() => { status.textContent=''; status.className='upload-status'; }, 3000);
    } else {
      status.className = 'upload-status error';
      status.textContent = data.error || 'Detection failed';
      showToast('error', data.error || 'Detection failed');
    }
  } catch (err) {
    status.className = 'upload-status error';
    status.textContent = 'Upload failed: ' + err.message;
    showToast('error', 'Upload failed: ' + err.message);
  }
}

// ===== DISPLAY RESULT =====
function displayDetectionResult(result, file) {
  const card = document.getElementById('detectionResult');
  const isReal = result.prediction === 'REAL';

  // Load original image
  const reader = new FileReader();
  reader.onload = (e) => { document.getElementById('resultImage').src = e.target.result; };
  reader.readAsDataURL(file);

  // Load Grad-CAM heatmap — API stores it as response['gradcam_image'] (api_routes.py line 73)
  const heatmapImg = document.getElementById('heatmapImage');
  const gradcamNote = document.getElementById('gradcamNote');
  const btnHeatmap = document.getElementById('btnHeatmap');
  const b64 = result.gradcam_image || result.gradcam_base64;   // support both field names
  if (b64) {
    heatmapImg.src = `data:image/jpeg;base64,${b64}`;
    if (btnHeatmap) { btnHeatmap.style.display = ''; btnHeatmap.disabled = false; }
    if (gradcamNote) gradcamNote.style.display = 'block';

    // Apply default preference
    if (localStorage.getItem('pref_default_gradcam') === 'true') {
      const origImg = document.getElementById('resultImage');
      const btnOrig = document.getElementById('btnOriginal');
      if (origImg) origImg.classList.add('gradcam-hidden');
      if (btnHeatmap) btnHeatmap.classList.add('active');
      if (btnOrig) btnOrig.classList.remove('active');
    }
  } else {
    heatmapImg.removeAttribute('src');                          // avoids broken-img from src=""
    if (btnHeatmap) { btnHeatmap.style.display = 'none'; btnHeatmap.disabled = true; }
    if (gradcamNote) gradcamNote.style.display = 'none';
  }

  // Verdict badge
  const badge = document.getElementById('verdictBadge');
  const verdictText = document.getElementById('verdictText');
  badge.className = `verdict-badge ${isReal ? 'real' : 'fake'}`;
  verdictText.textContent = isReal ? '\u2713 Real Image' : '\u26A0 Deepfake Detected';

  const textExpl = document.getElementById('textExplanation');
  if (textExpl && result.text_explanation) {
    textExpl.style.display = 'block';
    textExpl.textContent = result.text_explanation;
  } else if (textExpl) {
    textExpl.style.display = 'none';
  }

  // Confidence gauge
  const confidence = result.confidence || 0;
  const pct = (confidence * 100).toFixed(1);
  const fakeProbability = typeof result.fake_probability === 'number' ? result.fake_probability : null;
  const threshold = typeof result.decision_threshold === 'number' ? result.decision_threshold : null;
  const fill = document.getElementById('gaugeFill');
  const val = document.getElementById('gaugeValue');
  fill.style.width = '0%';
  fill.className = 'gauge-fill ' + (pct >= 80 ? 'high' : pct >= 50 ? 'med' : 'low');
  setTimeout(() => { fill.style.width = pct + '%'; }, 50);
  val.textContent = '0%';
  let start = null;
  const animVal = (ts) => {
    if (!start) start = ts;
    const prog = Math.min((ts - start) / 1200, 1);
    const ease = 1 - Math.pow(1 - prog, 3);
    val.textContent = (ease * pct).toFixed(1) + '%';
    if (prog < 1) requestAnimationFrame(animVal);
  };
  requestAnimationFrame(animVal);

  // Meta rows
  document.getElementById('predictionText').textContent = result.prediction;
  document.getElementById('confidenceText').textContent = pct + '%';
  const fakeProbText = document.getElementById('fakeProbabilityText');
  const thresholdText = document.getElementById('thresholdText');
  if (fakeProbText) fakeProbText.textContent = fakeProbability === null ? 'N/A' : (fakeProbability * 100).toFixed(2) + '%';
  if (thresholdText) thresholdText.textContent = threshold === null ? 'N/A' : (threshold * 100).toFixed(2) + '%';
  document.getElementById('processingTimeText').textContent =
    result.processing_time ? result.processing_time.toFixed(3) + 's' : 'N/A';

  // Show original by default
  document.getElementById('resultImage').classList.remove('gradcam-hidden');
  heatmapImg.classList.add('gradcam-hidden');
  const btnOrig = document.getElementById('btnOriginal');
  if (btnOrig) { btnOrig.classList.add('active'); }
  if (btnHeatmap) { btnHeatmap.classList.remove('active'); }

  card.classList.add('show');
}

// ===== GRAD-CAM TOGGLE =====
function setupGradCamToggle() {
  const btnOriginal = document.getElementById('btnOriginal');
  const btnHeatmap = document.getElementById('btnHeatmap');
  const origImg = document.getElementById('resultImage');
  const heatImg = document.getElementById('heatmapImage');
  if (!btnOriginal || !btnHeatmap) return;

  btnOriginal.addEventListener('click', () => {
    origImg.classList.remove('gradcam-hidden');
    heatImg.classList.add('gradcam-hidden');
    btnOriginal.classList.add('active');
    btnHeatmap.classList.remove('active');
  });
  btnHeatmap.addEventListener('click', () => {
    if (!heatImg.src || !heatImg.src.startsWith('data:image')) {
      showToast('info', 'No Grad-CAM data available for this image.');
      return;
    }
    heatImg.classList.remove('gradcam-hidden');
    origImg.classList.add('gradcam-hidden');
    btnHeatmap.classList.add('active');
    btnOriginal.classList.remove('active');
  });
}

// ===== PREFERENCES =====
function setupPreferences() {
  const toggle = document.getElementById('defaultGradcam');
  if (!toggle) return;
  toggle.checked = localStorage.getItem('pref_default_gradcam') === 'true';
  toggle.addEventListener('change', (e) => {
    localStorage.setItem('pref_default_gradcam', e.target.checked);
    showToast('success', 'Preferences saved');
  });
}

// ===== HELPER =====
async function loadDetectionHistory() {
  const container = document.getElementById('historyContainer');
  const empty = document.getElementById('historyEmpty');
  if (!container) return;

  // Skeleton
  container.innerHTML = [1,2,3].map(() =>
    `<div class="skeleton skeleton-card"></div>`
  ).join('');
  if (empty) empty.style.display = 'none';

  try {
    const res = await fetch('/api/detection/history?page=1&limit=20');
    const data = await res.json();
    container.innerHTML = '';

    if (data.detections && data.detections.length > 0) {
      data.detections.forEach(d => container.appendChild(createHistoryCard(d)));
      if (empty) empty.style.display = 'none';
    } else {
      if (empty) empty.style.display = 'block';
    }
  } catch (err) {
    container.innerHTML = '';
    showToast('error', 'Failed to load history');
  }
}

function createHistoryCard(d) {
  const isReal = d.prediction === 'REAL';
  const cls = isReal ? 'real' : 'fake';
  const icon = isReal ? '\u2713' : '\u26A0';
  const pct = ((d.confidence || 0) * 100).toFixed(1);
  const date = new Date(d.created_at).toLocaleDateString('en-US', { month:'short', day:'numeric', year:'numeric' });

  const div = document.createElement('div');
  div.className = `history-card ${cls}`;
  div.innerHTML = `
    <div class="history-card-header">
      <div class="history-fname">${d.filename || 'Unknown'}</div>
      <button class="history-del" onclick="deleteDetection('${d.id}')" title="Delete">\u{1F5D1}\uFE0F</button>
    </div>
    <div class="history-badge ${cls}">${icon} ${d.prediction}</div>
    <div class="history-meta">
      <span>Confidence: <strong>${pct}%</strong></span>
      <span>Date: ${date}</span>
    </div>
  `;
  return div;
}

async function deleteDetection(id) {
  if (!confirm('Delete this detection record?')) return;
  try {
    const res = await fetch(`/api/detection/delete/${id}`, { method:'DELETE' });
    if (res.ok) { loadDetectionHistory(); showToast('success','Detection deleted'); }
    else { showToast('error','Failed to delete'); }
  } catch { showToast('error','Network error'); }
}
window.deleteDetection = deleteDetection;

// ===== STATISTICS =====
let usageChartInstance = null;
let confidenceChartInstance = null;

async function loadStatistics(animate = false) {
  try {
    const res = await fetch('/api/detection/stats');
    const data = await res.json();
    const set = (id, val) => {
      const el = document.getElementById(id);
      if (!el) return;
      if (animate && typeof animateCounter !== 'undefined') {
        el.setAttribute('data-target', val);
        animateCounter(el, parseFloat(val) || 0, el.getAttribute('data-suffix') || '');
      } else {
        el.textContent = val;
      }
    };
    set('totalDetections', data.total_detections || 0);
    set('realCount', data.real_images || 0);
    set('deepfakeCount', data.deepfake_images || 0);
    const avgPct = ((data.average_confidence || 0) * 100).toFixed(1) + '%';
    const avgEl = document.getElementById('avgConfidence');
    if (avgEl) avgEl.textContent = avgPct;

    if (typeof Chart !== 'undefined' && data.timeline) {
      renderCharts(data);
    }
  } catch (err) { showToast('error','Failed to load statistics'); }
}

function renderCharts(data) {
  const usageCtx = document.getElementById('usageChart');
  const confCtx = document.getElementById('confidenceChart');
  if (!usageCtx || !confCtx) return;

  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  const textColor = isDark ? '#9ca3af' : '#4b5563';
  const gridColor = isDark ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.05)';

  Chart.defaults.color = textColor;
  Chart.defaults.font.family = "'Inter', sans-serif";

  if (usageChartInstance) usageChartInstance.destroy();
  usageChartInstance = new Chart(usageCtx, {
    type: 'line',
    data: {
      labels: data.timeline.dates.length ? data.timeline.dates : ['No Data'],
      datasets: [{
        label: 'Detections',
        data: data.timeline.counts.length ? data.timeline.counts : [0],
        borderColor: '#6366f1',
        backgroundColor: 'rgba(99, 102, 241, 0.2)',
        borderWidth: 2,
        tension: 0.3,
        fill: true
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: {
        y: { beginAtZero: true, grid: { color: gridColor }, ticks: { stepSize: 1 } },
        x: { grid: { display: false } }
      },
      plugins: { legend: { display: false } }
    }
  });

  if (confidenceChartInstance) confidenceChartInstance.destroy();
  confidenceChartInstance = new Chart(confCtx, {
    type: 'bar',
    data: {
      labels: ['0-20%', '20-40%', '40-60%', '60-80%', '80-100%'],
      datasets: [{
        label: 'Images',
        data: data.confidence_dist || [0,0,0,0,0],
        backgroundColor: [
          'rgba(239, 68, 68, 0.6)',
          'rgba(245, 158, 11, 0.6)',
          'rgba(16, 185, 129, 0.6)',
          'rgba(56, 189, 248, 0.6)',
          'rgba(99, 102, 241, 0.6)'
        ],
        borderRadius: 4
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: {
        y: { beginAtZero: true, grid: { color: gridColor }, ticks: { stepSize: 1 } },
        x: { grid: { display: false } }
      },
      plugins: { legend: { display: false } }
    }
  });
}

// ===== REFRESH BUTTON =====
function setupRefreshButton() {
  const btn = document.getElementById('refreshBtn');
  if (btn) btn.addEventListener('click', loadDetectionHistory);
}

// ===== PASSWORD CHANGE =====
function setupPasswordChange() {
  const btn = document.getElementById('changePasswordBtn');
  if (!btn) return;
  btn.addEventListener('click', async () => {
    const old = document.getElementById('currentPassword').value;
    const np = document.getElementById('newPassword').value;
    const cp = document.getElementById('confirmPassword').value;
    const msg = document.getElementById('passwordMessage');
    if (!old || !np || !cp) { showMsg(msg,'error','All fields required'); return; }
    if (np !== cp) { showMsg(msg,'error','Passwords do not match'); return; }
    try {
      const res = await fetch('/api/auth/change-password', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({old_password:old,new_password:np,confirm_password:cp}),
        credentials:'include'
      });
      const data = await res.json();
      if (res.ok) {
        showMsg(msg,'success',data.message || 'Password updated!');
        showToast('success','Password changed successfully');
        ['currentPassword','newPassword','confirmPassword'].forEach(id => {
          document.getElementById(id).value = '';
        });
      } else { showMsg(msg,'error',data.error || 'Failed'); }
    } catch { showMsg(msg,'error','Network error'); }
  });
}

function showMsg(el, type, text) {
  if (!el) return;
  el.className = `message ${type}`;
  el.textContent = text;
  if (type === 'success') setTimeout(() => { el.className='message'; el.textContent=''; }, 3500);
}
