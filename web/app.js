/* ============================================================
   Async Standup Agent — JavaScript
   Handles recording, submission, status polling, and digest display
   ============================================================ */

const API_BASE = "http://localhost:8000";

// ─────────────────────────────────────────────
// Tab Navigation
// ─────────────────────────────────────────────

function showTab(tabName) {
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
  document.getElementById(`tab-${tabName}-panel`).classList.add("active");
  document.getElementById(`tab-${tabName}`).classList.add("active");

  if (tabName === "status") loadStatus();
  if (tabName === "digest") loadDigest();
}

// ─────────────────────────────────────────────
// Voice Recording
// ─────────────────────────────────────────────

let mediaRecorder = null;
let audioChunks = [];
let recordingInterval = null;
let recordingSeconds = 0;
let recordedBlob = null;

async function toggleRecording() {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    stopRecording();
  } else {
    await startRecording();
  }
}

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaRecorder = new MediaRecorder(stream);
    audioChunks = [];
    recordedBlob = null;

    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) audioChunks.push(e.data);
    };

    mediaRecorder.onstop = () => {
      recordedBlob = new Blob(audioChunks, { type: "audio/webm" });
      const url = URL.createObjectURL(recordedBlob);
      document.getElementById("audio-playback").src = url;
      document.getElementById("playback-section").style.display = "flex";
      stream.getTracks().forEach(t => t.stop());
    };

    mediaRecorder.start(100);
    recordingSeconds = 0;

    // UI update
    const btn = document.getElementById("btn-record");
    btn.classList.add("recording");
    document.getElementById("record-label").textContent = "Stop Recording";
    document.getElementById("record-icon").textContent = "⏹️";
    document.getElementById("waveform-container").querySelector(".wave-bars").classList.add("active");
    document.getElementById("playback-section").style.display = "none";

    // Timer
    recordingInterval = setInterval(() => {
      recordingSeconds++;
      const m = String(Math.floor(recordingSeconds / 60)).padStart(2, "0");
      const s = String(recordingSeconds % 60).padStart(2, "0");
      document.getElementById("recording-time").textContent = `${m}:${s}`;

      // Auto-stop at 90 seconds
      if (recordingSeconds >= 90) stopRecording();
    }, 1000);

  } catch (err) {
    console.error("Microphone error:", err);
    showSubmitStatus("❌ Microphone access denied. Please allow microphone permissions.", "error");
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
  }
  clearInterval(recordingInterval);

  const btn = document.getElementById("btn-record");
  btn.classList.remove("recording");
  document.getElementById("record-label").textContent = "Record Again";
  document.getElementById("record-icon").textContent = "🎤";
  document.getElementById("waveform-container").querySelector(".wave-bars").classList.remove("active");
}

function discardRecording() {
  recordedBlob = null;
  audioChunks = [];
  document.getElementById("playback-section").style.display = "none";
  document.getElementById("audio-playback").src = "";
  document.getElementById("record-label").textContent = "Start Recording";
  document.getElementById("record-icon").textContent = "🎤";
  document.getElementById("recording-time").textContent = "00:00";
  hideSubmitStatus();
}

// ─────────────────────────────────────────────
// Submit Recording
// ─────────────────────────────────────────────

async function submitRecording() {
  const name = document.getElementById("member-name").value.trim();
  if (!name) {
    showSubmitStatus("❌ Please enter your name before submitting.", "error");
    return;
  }
  if (!recordedBlob) {
    showSubmitStatus("❌ Please record your standup first.", "error");
    return;
  }

  const btn = document.getElementById("btn-submit");
  btn.disabled = true;
  document.getElementById("submit-spinner").style.display = "inline";
  showSubmitStatus("⏳ Uploading your audio...", "info");

  try {
    const formData = new FormData();
    formData.append("audio", recordedBlob, "standup.webm");
    formData.append("member_name", name);
    formData.append("member_id", `web_${name.toLowerCase().replace(/\s+/g, "_")}`);

    const response = await fetch(`${API_BASE}/submit`, {
      method: "POST",
      body: formData,
    });

    const result = await response.json();

    if (result.success) {
      showSubmitStatus(
        `✅ Update received! Your standup is being transcribed and extracted in the background. The team digest will be generated at cutoff time. 🚀`,
        "success"
      );
      discardRecording();
    } else {
      showSubmitStatus(`❌ ${result.message || "Submission failed."}`, "error");
    }
  } catch (err) {
    console.error("Submit error:", err);
    showSubmitStatus("❌ Could not connect to server. Make sure the backend is running.", "error");
  } finally {
    btn.disabled = false;
    document.getElementById("submit-spinner").style.display = "none";
  }
}

function showSubmitStatus(msg, type) {
  const el = document.getElementById("submit-status");
  el.textContent = msg;
  el.className = `status-message ${type}`;
  el.style.display = "block";
}
function hideSubmitStatus() {
  document.getElementById("submit-status").style.display = "none";
}

// ─────────────────────────────────────────────
// Status Tab
// ─────────────────────────────────────────────

async function loadStatus() {
  const loading = document.getElementById("status-loading");
  const content = document.getElementById("status-content");
  loading.style.display = "flex";
  content.style.display = "none";

  try {
    const resp = await fetch(`${API_BASE}/status`);
    const data = await resp.json();

    document.getElementById("status-summary").innerHTML = `
      <span class="status-count">${data.total}</span>
      <span>member${data.total !== 1 ? "s" : ""} checked in today (${data.date})</span>
    `;

    const grid = document.getElementById("member-grid");
    if (data.updates && data.updates.length > 0) {
      grid.innerHTML = data.updates.map(u => `
        <div class="member-card">
          <div class="member-card-name">
            <span>${u.has_transcript ? "✅" : "⏳"}</span>
            ${escapeHtml(u.member_name)}
          </div>
          <div class="member-card-field"><strong>Done:</strong> ${escapeHtml(u.done || "Processing...")}</div>
          <div class="member-card-field"><strong>Today:</strong> ${escapeHtml(u.today || "Processing...")}</div>
          <div class="member-card-field"><strong>Blockers:</strong> ${escapeHtml(u.blockers || "None")}</div>
        </div>
      `).join("");
    } else {
      grid.innerHTML = `<p style="color:var(--text-muted);font-size:0.9rem;">No submissions yet today.</p>`;
    }

    content.style.display = "flex";
    content.style.flexDirection = "column";
    content.style.gap = "16px";
  } catch (err) {
    console.error("Status error:", err);
  } finally {
    loading.style.display = "none";
    content.style.display = "flex";
  }
}

// ─────────────────────────────────────────────
// Trigger Digest
// ─────────────────────────────────────────────

async function triggerDigest() {
  const btn = document.getElementById("btn-trigger");
  const statusEl = document.getElementById("trigger-status");

  btn.disabled = true;
  btn.textContent = "⏳ Triggering...";
  statusEl.style.display = "none";

  try {
    const resp = await fetch(`${API_BASE}/digest/trigger`, { method: "POST" });
    const data = await resp.json();

    statusEl.className = "status-message info";
    statusEl.textContent = `${data.message} Switch to the Digest tab after ~30 seconds.`;
    statusEl.style.display = "block";
  } catch (err) {
    statusEl.className = "status-message error";
    statusEl.textContent = "❌ Could not trigger pipeline. Is the backend running?";
    statusEl.style.display = "block";
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate Digest Now";
  }
}

// ─────────────────────────────────────────────
// Digest Tab
// ─────────────────────────────────────────────

async function loadDigest() {
  const loading = document.getElementById("digest-loading");
  const content = document.getElementById("digest-content");
  const empty = document.getElementById("digest-empty");

  loading.style.display = "flex";
  content.style.display = "none";
  empty.style.display = "none";

  try {
    const resp = await fetch(`${API_BASE}/digest/latest`);

    if (resp.status === 404) {
      empty.style.display = "block";
      return;
    }

    const data = await resp.json();

    // Meta badges
    document.getElementById("digest-meta").innerHTML = `
      <span class="meta-badge date">📅 ${data.date}</span>
      <span class="meta-badge count">👥 ${data.total_members} members</span>
      <span class="meta-badge ${data.delivered_to_slack ? 'ok' : 'warn'}">
        ${data.delivered_to_slack ? '✅ Slack' : '⏳ Slack pending'}
      </span>
      <span class="meta-badge ${data.delivered_to_notion ? 'ok' : 'warn'}">
        ${data.delivered_to_notion ? '✅ Notion' : '⏳ Notion pending'}
      </span>
    `;

    // Blocker alerts
    const blockerEl = document.getElementById("blocker-alerts");
    if (data.blocker_links && data.blocker_links.length > 0) {
      blockerEl.innerHTML = `<h3 style="color:var(--text-secondary);font-size:0.9rem;font-weight:600;margin-bottom:8px;">🚨 Cross-Team Blockers Detected</h3>` +
        data.blocker_links.map(b => `
          <div class="blocker-card">
            <div class="blocker-header">
              ${escapeHtml(b.blocker_owner)} → ${escapeHtml(b.resolver_candidate)}
              <span style="font-size:0.75rem;margin-left:8px;background:rgba(239,68,68,0.2);padding:2px 8px;border-radius:100px;">
                ${b.urgency.toUpperCase()}
              </span>
            </div>
            <div class="blocker-detail">
              <strong>Issue:</strong> ${escapeHtml(b.blocker_text)}<br>
              <strong>Why they can help:</strong> ${escapeHtml(b.resolver_rationale)}
            </div>
            <div class="confidence-bar">
              <div class="confidence-fill" style="width:${Math.round(b.confidence * 100)}%"></div>
            </div>
            <div style="font-size:0.75rem;color:var(--text-muted);margin-top:4px;">Confidence: ${Math.round(b.confidence * 100)}%</div>
          </div>
        `).join("");
    } else {
      blockerEl.innerHTML = "";
    }

    // Clusters
    const clusterEl = document.getElementById("cluster-grid");
    if (data.clusters && data.clusters.length > 0) {
      clusterEl.innerHTML = `<h3 style="color:var(--text-secondary);font-size:0.9rem;font-weight:600;margin-bottom:8px;">🧠 Work Themes</h3>` +
        `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;">` +
        data.clusters.map(c => `
          <div class="cluster-card">
            <div class="cluster-theme">🏷️ ${escapeHtml(c.theme)}</div>
            <div class="cluster-members">${c.member_names.map(n => escapeHtml(n)).join(", ")}</div>
          </div>
        `).join("") + `</div>`;
    } else {
      clusterEl.innerHTML = "";
    }

    // Markdown digest — render as real HTML (not raw markdown text)
    document.getElementById("digest-markdown").innerHTML = renderMarkdown(data.markdown_digest);

    content.style.display = "flex";
    content.style.flexDirection = "column";
    content.style.gap = "20px";

  } catch (err) {
    console.error("Digest error:", err);
    empty.style.display = "block";
  } finally {
    loading.style.display = "none";
  }
}

// ─────────────────────────────────────────────
// Utilities
// ─────────────────────────────────────────────

function escapeHtml(text) {
  if (!text) return "—";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Converts a simple Markdown string into HTML.
 * Handles: ## headings, **bold**, * bullet lists, blank lines as paragraphs.
 */
function renderMarkdown(md) {
  if (!md) return "";
  const lines = md.split("\n");
  let html = "";
  let inList = false;

  for (let line of lines) {
    // Heading level 2
    if (line.startsWith("## ")) {
      if (inList) { html += "</ul>"; inList = false; }
      const text = line.slice(3).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
      html += `<h2>${text}</h2>`;
    }
    // Heading level 3
    else if (line.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      const text = line.slice(4).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
      html += `<h3>${text}</h3>`;
    }
    // Bullet list item
    else if (line.startsWith("* ") || line.startsWith("- ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      const text = line.slice(2).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
      html += `<li>${text}</li>`;
    }
    // Bold standalone lines (like **Theme Name**)
    else if (line.trim().startsWith("**") && line.trim().endsWith("**")) {
      if (inList) { html += "</ul>"; inList = false; }
      const text = line.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
      html += `<p>${text}</p>`;
    }
    // Empty line — paragraph break
    else if (line.trim() === "") {
      if (inList) { html += "</ul>"; inList = false; }
    }
    // Normal paragraph
    else {
      if (inList) { html += "</ul>"; inList = false; }
      const text = line.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
      html += `<p>${text}</p>`;
    }
  }

  if (inList) html += "</ul>";
  return html;
}

// Auto-load status on page load
document.addEventListener("DOMContentLoaded", () => {
  // Nothing to auto-load on submit tab
});
