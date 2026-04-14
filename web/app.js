/* ============================================================
   Standup Agent — App Logic
   ============================================================ */

const API_BASE = "http://localhost:8000";

// ── Tab Navigation ──────────────────────────────────────────

function showTab(name) {
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
  document.getElementById(`tab-${name}-panel`).classList.add("active");
  document.getElementById(`nav-${name}`).classList.add("active");
  if (name === "status") loadStatus();
  if (name === "digest") loadDigest();
}

// ── Recording ───────────────────────────────────────────────

let mediaRecorder = null;
let audioChunks   = [];
let timerInterval = null;
let elapsedSec    = 0;
let recordedBlob  = null;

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

    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data); };
    mediaRecorder.onstop = () => {
      recordedBlob = new Blob(audioChunks, { type: "audio/webm" });
      const url = URL.createObjectURL(recordedBlob);
      document.getElementById("audio-playback").src = url;
      document.getElementById("playback-section").style.display = "flex";
      stream.getTracks().forEach(t => t.stop());
    };

    mediaRecorder.start(100);
    elapsedSec = 0;

    // UI → recording state
    document.getElementById("rec-idle").style.display = "none";
    document.getElementById("rec-active").style.display = "flex";
    document.getElementById("recorder-area").classList.add("recording");
    document.getElementById("playback-section").style.display = "none";
    hideStatus();

    const btn = document.getElementById("btn-record");
    btn.classList.add("recording");
    btn.querySelector("#record-label").textContent = "Stop Recording";

    timerInterval = setInterval(() => {
      elapsedSec++;
      const m = String(Math.floor(elapsedSec / 60)).padStart(2, "0");
      const s = String(elapsedSec % 60).padStart(2, "0");
      document.getElementById("recording-time").textContent = `${m}:${s}`;
      if (elapsedSec >= 90) stopRecording();
    }, 1000);

  } catch (err) {
    showStatus("Microphone access denied. Please allow permissions in your browser.", "error");
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state === "recording") mediaRecorder.stop();
  clearInterval(timerInterval);

  document.getElementById("rec-idle").style.display = "flex";
  document.getElementById("rec-active").style.display = "none";
  document.getElementById("recorder-area").classList.remove("recording");

  const btn = document.getElementById("btn-record");
  btn.classList.remove("recording");
  btn.querySelector("#record-label").textContent = "Record Again";
}

function discardRecording() {
  recordedBlob = null;
  audioChunks  = [];
  document.getElementById("playback-section").style.display = "none";
  document.getElementById("audio-playback").src = "";
  document.getElementById("btn-record").querySelector("#record-label").textContent = "Start Recording";
  document.getElementById("recording-time").textContent = "00:00";
  hideStatus();
}

// ── Submit ──────────────────────────────────────────────────

async function submitRecording() {
  const name = document.getElementById("member-name").value.trim();
  if (!name)         return showStatus("Please enter your name.", "error");
  if (!recordedBlob) return showStatus("Please record your voice note first.", "error");

  const btn = document.getElementById("btn-submit");
  btn.disabled = true;
  document.getElementById("submit-spinner").style.display = "inline-flex";
  showStatus("Uploading...", "info");

  try {
    const form = new FormData();
    form.append("audio", recordedBlob, "standup.webm");
    form.append("member_name", name);
    form.append("member_id", `web_${name.toLowerCase().replace(/\s+/g, "_")}`);

    const res  = await fetch(`${API_BASE}/submit`, { method: "POST", body: form });
    const data = await res.json();

    if (data.success) {
      showStatus("Submitted! Whisper is transcribing your audio in the background.", "success");
      discardRecording();
    } else {
      showStatus(data.message || "Submission failed.", "error");
    }
  } catch {
    showStatus("Could not reach server. Is uvicorn running?", "error");
  } finally {
    btn.disabled = false;
    document.getElementById("submit-spinner").style.display = "none";
  }
}

function showStatus(msg, type) {
  const el = document.getElementById("submit-status");
  el.textContent = msg;
  el.className = `inline-status ${type}`;
  el.style.display = "block";
}

function hideStatus() {
  document.getElementById("submit-status").style.display = "none";
}

// ── Status Tab ──────────────────────────────────────────────

async function loadStatus() {
  document.getElementById("status-loading").style.display = "flex";
  document.getElementById("status-content").style.display = "none";

  try {
    const res  = await fetch(`${API_BASE}/status`);
    const data = await res.json();

    document.getElementById("status-summary").innerHTML = `
      <span class="status-count">${data.total}</span>
      <span>member${data.total !== 1 ? "s" : ""} checked in — ${data.date}</span>
    `;

    const grid = document.getElementById("member-grid");
    if (data.updates && data.updates.length > 0) {
      grid.innerHTML = data.updates.map(u => {
        const initials = u.member_name.split(" ").map(w => w[0]).join("").slice(0, 2).toUpperCase();
        const ready    = u.has_transcript;
        return `
          <div class="member-card">
            <div class="member-card-header">
              <div class="member-avatar">${initials}</div>
              <span class="member-name">${esc(u.member_name)}</span>
              <span class="member-badge ${ready ? "done" : "pending"}">${ready ? "Ready" : "Processing"}</span>
            </div>
            <div class="member-fields">
              <div class="member-field">
                <label>Done</label>
                <p>${esc(u.done || (ready ? "—" : "Transcribing..."))}</p>
              </div>
              <div class="member-field">
                <label>Today</label>
                <p>${esc(u.today || (ready ? "—" : "Extracting..."))}</p>
              </div>
              <div class="member-field">
                <label>Blockers</label>
                <p>${esc(u.blockers || "None")}</p>
              </div>
            </div>
          </div>
        `;
      }).join("");
    } else {
      grid.innerHTML = `<p style="color:var(--text-3);font-size:13px;padding:12px 0;">No submissions yet today.</p>`;
    }

    document.getElementById("status-loading").style.display = "none";
    document.getElementById("status-content").style.display = "block";
  } catch {
    document.getElementById("status-loading").style.display = "none";
    document.getElementById("status-content").style.display = "block";
  }
}

// ── Trigger Digest ──────────────────────────────────────────

async function triggerDigest() {
  const btn = document.getElementById("btn-trigger");
  const bar = document.getElementById("trigger-status");
  btn.disabled = true;
  btn.textContent = "Generating...";
  bar.style.display = "none";

  try {
    const res  = await fetch(`${API_BASE}/digest/trigger`, { method: "POST" });
    const data = await res.json();
    bar.textContent = data.message + " Switch to the Digest tab in about 30 seconds.";
    bar.className = "alert-bar";
    bar.style.display = "block";
  } catch {
    bar.textContent = "Could not trigger pipeline. Is the server running?";
    bar.className = "alert-bar";
    bar.style.cssText += "background:var(--red-dim);color:var(--red);border-color:rgba(248,113,113,0.25);display:block;";
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate digest";
  }
}

// ── Digest Tab ──────────────────────────────────────────────

async function loadDigest() {
  document.getElementById("digest-loading").style.display = "flex";
  document.getElementById("digest-content").style.display = "none";
  document.getElementById("digest-empty").style.display = "none";

  try {
    const res = await fetch(`${API_BASE}/digest/latest`);

    if (res.status === 404) {
      document.getElementById("digest-empty").style.display = "flex";
      return;
    }

    const data = await res.json();

    // Meta row
    document.getElementById("digest-meta").innerHTML = `
      <span class="meta-chip date">📅 ${data.date}</span>
      <span class="meta-chip count">👥 ${data.total_members} members</span>
      <span class="meta-chip ${data.delivered_to_slack ? "ok" : "warn"}">${data.delivered_to_slack ? "✓ Slack" : "Slack pending"}</span>
      <span class="meta-chip ${data.delivered_to_notion ? "ok" : "warn"}">${data.delivered_to_notion ? "✓ Notion" : "Notion pending"}</span>
    `;

    // Blockers
    const blockerEl = document.getElementById("blocker-alerts");
    if (data.blocker_links && data.blocker_links.length > 0) {
      blockerEl.innerHTML =
        `<div class="section-label" style="margin-bottom:8px;">Cross-team blockers</div>` +
        data.blocker_links.map(b => `
          <div class="blocker-item">
            <div class="blocker-item-header">
              <span class="blocker-names">${esc(b.blocker_owner)} → ${esc(b.resolver_candidate)}</span>
              <span class="blocker-urgency">${b.urgency.toUpperCase()}</span>
            </div>
            <div class="blocker-detail">${esc(b.blocker_text)}<br/><span style="margin-top:3px;display:block;">${esc(b.resolver_rationale)}</span></div>
            <div class="blocker-confidence"><div class="blocker-confidence-fill" style="width:${Math.round(b.confidence * 100)}%"></div></div>
          </div>
        `).join("");
    } else {
      blockerEl.innerHTML = "";
    }

    // Clusters
    const clusterEl = document.getElementById("cluster-grid");
    if (data.clusters && data.clusters.length > 0) {
      clusterEl.innerHTML =
        `<div class="section-label" style="margin-bottom:8px;">Work themes</div>` +
        `<div class="cluster-items">` +
        data.clusters.map(c => `
          <div class="cluster-item">
            <div class="cluster-theme-label">${esc(c.theme)}</div>
            <div class="cluster-member-names">${c.member_names.map(n => esc(n)).join(", ")}</div>
          </div>
        `).join("") +
        `</div>`;
    } else {
      clusterEl.innerHTML = "";
    }

    // Markdown → HTML
    document.getElementById("digest-markdown").innerHTML = renderMarkdown(data.markdown_digest);

    document.getElementById("digest-content").style.display = "block";
  } catch (err) {
    console.error(err);
    document.getElementById("digest-empty").style.display = "flex";
  } finally {
    document.getElementById("digest-loading").style.display = "none";
  }
}

// ── Markdown Renderer ───────────────────────────────────────

function renderMarkdown(md) {
  if (!md) return "";
  const lines = md.split("\n");
  let html   = "";
  let inList = false;

  for (const line of lines) {
    if (line.startsWith("## ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${bold(line.slice(3))}</h2>`;
    } else if (line.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${bold(line.slice(4))}</h3>`;
    } else if (line.startsWith("* ") || line.startsWith("- ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${bold(line.slice(2))}</li>`;
    } else if (line.trim() === "") {
      if (inList) { html += "</ul>"; inList = false; }
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${bold(line)}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

function bold(text) {
  return text.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
}

// ── Utilities ───────────────────────────────────────────────

function esc(text) {
  if (!text) return "—";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Click on recorder area = toggle recording
document.getElementById("recorder-area").addEventListener("click", toggleRecording);
