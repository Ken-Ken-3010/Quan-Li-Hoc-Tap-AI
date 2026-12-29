// =========================================================================
// Trạm Quản Lí Học Tập & Dự Án AI - Frontend Logic
// =========================================================================

let currentTab = "dashboard";
let cachedProjects = [];
let swRegistration = null;

// Pomodoro state
let pomoTotalSec = 25 * 60;
let pomoLeftSec = 25 * 60;
let pomoLabel = "Học sâu 25p";
let pomoTimer = null;

// Active video player state
let activeVideo = null;
let videoSaveInterval = null;

// Active G-code preview state
let activeGcodeData = null;
let gcodeView3D = true;

const TAB_TITLES = {
  dashboard: "Bảng điều khiển trung tâm",
  projects: "Trung tâm Quản lí & Phát triển Dự án",
  tasks: "Quản lí Tác vụ, Kanban & Nhắc hạn",
  videos: "Kho Video Bài học Đa nền tảng",
  files: "Kho Lưu trữ File Thiết kế & Tài liệu",
  notifications: "Trung tâm Thông báo Quan trọng",
  settings: "Cài đặt Hệ thống, Gemini AI & Sao lưu",
};

// -------------------------
// Initialization & PWA / SW
// -------------------------
document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  await registerServiceWorker();
  updateNotificationButtonUI();
  setupScratchpadAutosave();

  await refreshAllProjectDropdowns();
  await loadDashboard();
  await loadAIChatHistory();

  // Poll backend every 15s for approaching deadlines / completed video downloads
  setInterval(pollPendingOSNotifications, 15000);
  setTimeout(pollPendingOSNotifications, 2500);
});

async function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    try {
      swRegistration = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
      navigator.serviceWorker.addEventListener("message", (event) => {
        if (event.data && event.data.type === "NAVIGATE_TAB" && event.data.tab) {
          switchTab(event.data.tab);
        }
      });
    } catch (err) {
      console.warn("SW register skipped:", err);
    }
  }
}

function initTheme() {
  const saved = localStorage.getItem("learn_hub_theme") || "dark";
  if (saved === "light") {
    document.body.classList.add("light-theme");
    document.getElementById("btnThemeToggle").textContent = "🌙";
  } else {
    document.getElementById("btnThemeToggle").textContent = "☀️";
  }
}

function toggleTheme() {
  const isLight = document.body.classList.toggle("light-theme");
  localStorage.setItem("learn_hub_theme", isLight ? "light" : "dark");
  document.getElementById("btnThemeToggle").textContent = isLight ? "🌙" : "☀️";
}

function toggleMobileSidebar() {
  document.getElementById("sidebar").classList.toggle("open");
}

function switchTab(tab) {
  currentTab = tab;
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tab}`);
  });
  document.getElementById("pageHeading").textContent = TAB_TITLES[tab] || "Trạm Học Tập AI";
  document.getElementById("sidebar").classList.remove("open");

  if (tab === "dashboard") loadDashboard();
  if (tab === "projects") loadProjects();
  if (tab === "tasks") loadTasks();
  if (tab === "videos") loadVideos();
  if (tab === "files") loadFiles();
  if (tab === "notifications") loadNotifications();
  if (tab === "settings") loadSettingsTab();
}

// -------------------------
// Helper Utilities
// -------------------------
async function apiFetch(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    let msg = `Lỗi HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      msg = data.detail || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  return resp.json();
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "0 KB";
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatTimeSec(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}

function parseTimeStr(str) {
  const parts = String(str || "0").trim().split(":").map(Number);
  if (parts.length === 2 && !isNaN(parts[0]) && !isNaN(parts[1])) {
    return parts[0] * 60 + parts[1];
  }
  if (parts.length === 3) {
    return (parts[0] || 0) * 3600 + (parts[1] || 0) * 60 + (parts[2] || 0);
  }
  return Number(str) || 0;
}

function showToast(title, body = "") {
  const stack = document.getElementById("toastStack");
  const el = document.createElement("div");
  el.className = "toast-item";
  el.innerHTML = `<div style="font-weight:700; font-size:0.88rem;">${escapeHtml(title)}</div>` +
    (body ? `<div style="font-size:0.8rem; color:var(--text-secondary); margin-top:3px;">${escapeHtml(body)}</div>` : "");
  stack.appendChild(el);
  setTimeout(() => el.remove(), 4800);
}

function playAlertBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    osc.frequency.setValueAtTime(1174, ctx.currentTime + 0.12);
    gain.gain.setValueAtTime(0.12, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.38);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.4);
  } catch (_) {}
}

function openModal(id) {
  document.getElementById(id).classList.add("open");
}

function closeModal(id) {
  document.getElementById(id).classList.remove("open");
}

// -------------------------
// OS / Device Notification Bar
// -------------------------
function updateNotificationButtonUI() {
  const btn = document.getElementById("btnEnableOSNotif");
  if (!("Notification" in window)) {
    btn.textContent = "🔕 Trình duyệt không hỗ trợ Push";
    return;
  }
  if (Notification.permission === "granted") {
    btn.textContent = "✅ Thông báo thiết bị: Đã bật";
    btn.className = "btn btn-success btn-sm";
  } else if (Notification.permission === "denied") {
    btn.textContent = "⚠️ Quyền thông báo bị chặn";
  } else {
    btn.textContent = "🔔 Bật thông báo thiết bị";
  }
}

async function requestAndTestOSNotification() {
  if (!("Notification" in window)) {
    showToast("Thiết bị không hỗ trợ Web Notification API");
    return;
  }
  if (Notification.permission !== "granted") {
    const perm = await Notification.requestPermission();
    updateNotificationButtonUI();
    if (perm !== "granted") {
      showToast("Chưa cấp quyền thông báo", "Hãy cho phép quyền Thông báo trên thanh địa chỉ trình duyệt.");
      return;
    }
  }
  await sendTestNotification();
}

async function fireDeviceBarNotification(title, body, linkTab = "dashboard", urgent = false) {
  showToast(title, body);
  playAlertBeep();

  if (!("Notification" in window) || Notification.permission !== "granted") {
    return;
  }
  try {
    if (swRegistration && swRegistration.active) {
      swRegistration.active.postMessage({
        type: "SHOW_OS_NOTIFICATION",
        title,
        body,
        link_tab: linkTab,
        urgent,
      });
    } else {
      const n = new Notification(title, {
        body,
        icon: "/static/icons/icon.svg",
      });
      n.onclick = () => {
        window.focus();
        switchTab(linkTab);
      };
    }
  } catch (_) {}
}

async function pollPendingOSNotifications() {
  try {
    const items = await apiFetch("/api/notifications/pending-os");
    for (const item of items) {
      await fireDeviceBarNotification(
        item.title,
        item.body,
        item.link_tab || "tasks",
        item.level === "urgent"
      );
    }
    if (items.length > 0) {
      if (currentTab === "dashboard") loadDashboard();
      if (currentTab === "notifications") loadNotifications();
      if (currentTab === "videos") loadVideos();
    }
  } catch (_) {}
}

async function sendTestNotification() {
  await apiFetch("/api/notifications/test", { method: "POST" });
  await pollPendingOSNotifications();
}

// -------------------------
// Populate Project Dropdowns
// -------------------------
async function refreshAllProjectDropdowns() {
  try {
    cachedProjects = await apiFetch("/api/projects?status=active_only");
  } catch (_) {
    cachedProjects = [];
  }
  const filterIds = ["taskProjectFilter", "videoProjectFilter", "fileProjectFilter"];
  for (const fid of filterIds) {
    const el = document.getElementById(fid);
    if (!el) continue;
    const prev = el.value;
    el.innerHTML = `<option value="">Tất cả dự án</option>` +
      cachedProjects.map((p) => `<option value="${p.id}">${escapeHtml(p.title)}</option>`).join("");
    el.value = prev;
  }

  const formIds = ["tfProject", "vuProject", "vlProject", "fuProject", "pomoProjectSelect"];
  for (const fid of formIds) {
    const el = document.getElementById(fid);
    if (!el) continue;
    const prev = el.value;
    el.innerHTML = `<option value="">-- Không gắn dự án --</option>` +
      cachedProjects.map((p) => `<option value="${p.id}">${escapeHtml(p.title)}</option>`).join("");
    el.value = prev;
  }
}

// -------------------------
// TAB 1: DASHBOARD
// -------------------------
async function loadDashboard() {
  try {
    const data = await apiFetch("/api/dashboard");
    const k = data.kpis;

    document.getElementById("kpiStreak").textContent = `${k.streak_days} ngày`;
    document.getElementById("kpiTodayMins").textContent = `${k.today_minutes} / ${k.daily_goal_minutes}p`;
    const pctGoal = Math.min(100, Math.round((k.today_minutes / Math.max(1, k.daily_goal_minutes)) * 100));
    document.getElementById("kpiGoalBar").style.width = `${pctGoal}%`;

    document.getElementById("kpiCompletion").textContent = `${k.completion_rate}%`;
    document.getElementById("kpiTasksSub").textContent = `${k.done_tasks} / ${k.total_tasks} tác vụ đã hoàn thành`;
    document.getElementById("kpiVaultCount").textContent = `${k.active_projects} dự án`;
    document.getElementById("kpiVaultSub").textContent = `${k.total_videos} video • ${k.total_files} file lưu trữ`;
    document.getElementById("dashTotalHoursLabel").textContent = `Tổng tích lũy: ${k.total_hours} giờ học`;

    // Sidebar badges
    document.getElementById("navBadgeProjects").textContent = k.active_projects;
    document.getElementById("navBadgeTasks").textContent = Math.max(0, k.total_tasks - k.done_tasks);
    document.getElementById("navBadgeVideos").textContent = k.total_videos;
    document.getElementById("navBadgeFiles").textContent = k.total_files;
    document.getElementById("navBadgeNotifs").textContent = k.unread_notifications;

    const dot = document.getElementById("topNotifDot");
    if (k.unread_notifications > 0) {
      dot.style.display = "flex";
      dot.textContent = k.unread_notifications;
    } else {
      dot.style.display = "none";
    }

    // Priority Tasks
    const ptEl = document.getElementById("dashPriorityTasks");
    if (!data.priority_tasks.length) {
      ptEl.innerHTML = `<div style="color:var(--text-muted); font-size:0.86rem;">Tuyệt vời! Hiện không có tác vụ tồn đọng nào.</div>`;
    } else {
      ptEl.innerHTML = data.priority_tasks.map((t) => `
        <div class="list-row">
          <div style="display:flex; align-items:center; gap:10px; min-width:0;">
            <input type="checkbox" style="width:17px; height:17px; cursor:pointer;" onchange="quickCompleteTask(${t.id})" title="Đánh dấu hoàn thành" />
            <div style="min-width:0;">
              <div style="font-weight:600; font-size:0.89rem;">${escapeHtml(t.title)}</div>
              <div style="font-size:0.75rem; color:var(--text-secondary);">
                ${t.project_title ? `<span style="color:${escapeHtml(t.project_color || '#818cf8')}">● ${escapeHtml(t.project_title)}</span>` : "Chung"}
                ${t.due_at ? ` • ⏰ ${escapeHtml(t.due_at.replace("T", " "))}` : ""}
              </div>
            </div>
          </div>
          <span class="badge prio-${t.priority}">${prioLabel(t.priority)}</span>
        </div>
      `).join("");
    }

    // Resume Videos
    const rvEl = document.getElementById("dashResumeVideos");
    if (!data.resume_videos.length) {
      rvEl.innerHTML = `<div style="color:var(--text-muted); font-size:0.85rem;">Chưa có video bài học nào đang xem dở. Hãy thêm video tại Kho Video!</div>`;
    } else {
      rvEl.innerHTML = data.resume_videos.map((v) => `
        <div class="list-row" style="cursor:pointer;" onclick="openVideoClassroom(${v.id})">
          <div>
            <div style="font-weight:600; font-size:0.88rem;">🎬 ${escapeHtml(v.title)}</div>
            <div style="font-size:0.75rem; color:var(--text-secondary);">
              Nguồn: ${escapeHtml(v.platform.toUpperCase())}
              ${v.last_position_sec > 0 ? ` • Đang dừng ở ${formatTimeSec(v.last_position_sec)}` : ""}
            </div>
          </div>
          <span class="btn btn-primary btn-sm">Học tiếp</span>
        </div>
      `).join("");
    }

    // Scratchpad
    const sp = document.getElementById("dashScratchpad");
    if (document.activeElement !== sp) {
      sp.value = data.scratchpad || "";
    }

    // Heatmap
    const hm = document.getElementById("heatmapGrid");
    hm.innerHTML = data.heatmap.map((cell) => {
      let lvl = "";
      if (cell.minutes >= 90) lvl = "heat-l4";
      else if (cell.minutes >= 60) lvl = "heat-l3";
      else if (cell.minutes >= 30) lvl = "heat-l2";
      else if (cell.minutes > 0) lvl = "heat-l1";
      return `<div class="heat-cell ${lvl}" title="${cell.date}: ${cell.minutes} phút học"></div>`;
    }).join("");
  } catch (err) {
    console.error(err);
  }
}

function prioLabel(p) {
  return { urgent: "Khẩn cấp", high: "Cao", medium: "Trung bình", low: "Thấp" }[p] || p;
}

function setupScratchpadAutosave() {
  let timer = null;
  const sp = document.getElementById("dashScratchpad");
  const st = document.getElementById("scratchStatus");
  sp.addEventListener("input", () => {
    st.textContent = "Đang lưu...";
    clearTimeout(timer);
    timer = setTimeout(async () => {
      await apiFetch("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ settings: { scratchpad_content: sp.value } }),
      });
      st.textContent = "Đã lưu ✓";
    }, 700);
  });
}

// -------------------------
// Pomodoro Timer
// -------------------------
function setPomodoroMode(mins, label) {
  clearInterval(pomoTimer);
  pomoTimer = null;
  pomoTotalSec = mins * 60;
  pomoLeftSec = pomoTotalSec;
  pomoLabel = label;
  document.getElementById("btnPomoStart").textContent = "▶ Bắt đầu";
  renderPomoTime();
}

function renderPomoTime() {
  document.getElementById("pomoDisplay").textContent = formatTimeSec(pomoLeftSec);
}

function togglePomodoro() {
  const btn = document.getElementById("btnPomoStart");
  if (pomoTimer) {
    clearInterval(pomoTimer);
    pomoTimer = null;
    btn.textContent = "▶ Tiếp tục";
    return;
  }
  btn.textContent = "⏸ Tạm dừng";
  pomoTimer = setInterval(async () => {
    pomoLeftSec--;
    renderPomoTime();
    if (pomoLeftSec <= 0) {
      clearInterval(pomoTimer);
      pomoTimer = null;
      btn.textContent = "▶ Bắt đầu";
      const studiedMins = Math.max(1, Math.round(pomoTotalSec / 60));
      await recordStudyMinutes(studiedMins, `Hoàn thành phiên ${pomoLabel}`);
      await fireDeviceBarNotification(
        "🎉 Hoàn thành phiên Pomodoro!",
        `Bạn đã tập trung ${studiedMins} phút (${pomoLabel}). Hãy nghỉ giải lao đôi chút nhé!`,
        "dashboard"
      );
      pomoLeftSec = pomoTotalSec;
      renderPomoTime();
    }
  }, 1000);
}

function resetPomodoro() {
  clearInterval(pomoTimer);
  pomoTimer = null;
  pomoLeftSec = pomoTotalSec;
  document.getElementById("btnPomoStart").textContent = "▶ Bắt đầu";
  renderPomoTime();
}

async function completePomodoroEarly() {
  const elapsedMins = Math.max(5, Math.round((pomoTotalSec - pomoLeftSec) / 60) || Math.round(pomoTotalSec / 60));
  await recordStudyMinutes(elapsedMins, `Lưu phiên học (${pomoLabel})`);
  showToast(`Đã ghi nhận +${elapsedMins} phút học tập!`);
  resetPomodoro();
}

async function recordStudyMinutes(minutes, note) {
  const pidVal = document.getElementById("pomoProjectSelect").value;
  await apiFetch("/api/study-logs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      project_id: pidVal ? Number(pidVal) : null,
      minutes,
      activity_type: "pomodoro",
      note,
    }),
  });
  loadDashboard();
}

// -------------------------
// TAB 2: PROJECTS HUB
// -------------------------
async function loadProjects() {
  const status = document.getElementById("projStatusFilter").value;
  const cat = document.getElementById("projCategoryFilter").value;
  const search = document.getElementById("projSearch").value;
  const list = await apiFetch(
    `/api/projects?status=${encodeURIComponent(status)}&category=${encodeURIComponent(cat)}&search=${encodeURIComponent(search)}`
  );

  const grid = document.getElementById("projectsGrid");
  if (!list.length) {
    grid.innerHTML = `<div class="card" style="grid-column:1/-1; text-align:center; color:var(--text-secondary);">Chưa có dự án nào khớp bộ lọc. Hãy bấm "+ Tạo Dự án mới"!</div>`;
    return;
  }

  grid.innerHTML = list.map((p) => `
    <div class="card project-card" style="border-top: 4px solid ${escapeHtml(p.color || '#6366f1')}">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">
        <div>
          <span class="badge prio-medium">${escapeHtml(p.category)}</span>
          <span class="badge prio-low">${escapeHtml(p.version_tag || 'v1.0')}</span>
          ${p.status === "archived" ? `<span class="badge prio-urgent">📦 Đã lưu trữ</span>` : ""}
        </div>
        <span style="font-weight:800; font-size:0.9rem; color:var(--accent);">${p.progress}%</span>
      </div>

      <div style="font-weight:700; font-size:1.03rem; cursor:pointer;" onclick="openProjectDetail(${p.id})">
        ${escapeHtml(p.title)}
      </div>
      <div style="font-size:0.83rem; color:var(--text-secondary); flex:1;">
        ${escapeHtml(p.description || "Chưa có mô tả")}
      </div>

      <div class="progress-track"><div class="progress-fill" style="width:${p.progress}%"></div></div>

      <div style="display:flex; justify-content:space-between; font-size:0.77rem; color:var(--text-muted);">
        <span>✅ ${p.done_tasks}/${p.total_tasks} việc • 🎬 ${p.video_count} video • 📦 ${p.file_count} file</span>
        <span>${p.deadline ? "📅 " + escapeHtml(p.deadline) : ""}</span>
      </div>

      <div style="display:flex; flex-wrap:wrap; gap:6px; padding-top:6px; border-top:1px solid var(--border-color);">
        <button class="btn btn-primary btn-sm" onclick="openProjectDetail(${p.id})">📂 Mở không gian</button>
        <button class="btn btn-secondary btn-sm" onclick='editProject(${JSON.stringify(p).replace(/'/g, "&#39;")})'>✏️ Sửa</button>
        <button class="btn btn-secondary btn-sm" onclick="cloneProject(${p.id})" title="Nhân bản lên phiên bản mới để phát triển tiếp">🚀 Bản mới</button>
        <button class="btn btn-secondary btn-sm" onclick="archiveProject(${p.id})">${p.status === "archived" ? "♻️ Khôi phục" : "📦 Lưu trữ"}</button>
        <button class="btn btn-danger btn-sm" onclick="deleteProject(${p.id})">🗑️</button>
      </div>
    </div>
  `).join("");
}

function openProjectModal() {
  document.getElementById("projectModalTitle").textContent = "Tạo Dự án mới";
  document.getElementById("pfId").value = "";
  document.getElementById("pfTitle").value = "";
  document.getElementById("pfCategory").value = "CAD / Inventor";
  document.getElementById("pfVersion").value = "v1.0";
  document.getElementById("pfStatus").value = "active";
  document.getElementById("pfDeadline").value = "";
  document.getElementById("pfColor").value = "#6366f1";
  document.getElementById("pfDesc").value = "";
  document.getElementById("pfNotes").value = "";
  openModal("projectModal");
}

function editProject(p) {
  document.getElementById("projectModalTitle").textContent = "Chỉnh sửa & Phát triển Dự án";
  document.getElementById("pfId").value = p.id;
  document.getElementById("pfTitle").value = p.title;
  document.getElementById("pfCategory").value = p.category || "Khác";
  document.getElementById("pfVersion").value = p.version_tag || "v1.0";
  document.getElementById("pfStatus").value = p.status || "active";
  document.getElementById("pfDeadline").value = p.deadline || "";
  document.getElementById("pfColor").value = p.color || "#6366f1";
  document.getElementById("pfDesc").value = p.description || "";
  document.getElementById("pfNotes").value = p.notes_md || "";
  openModal("projectModal");
}

async function submitProjectForm(e) {
  e.preventDefault();
  const id = document.getElementById("pfId").value;
  const payload = {
    title: document.getElementById("pfTitle").value,
    category: document.getElementById("pfCategory").value,
    version_tag: document.getElementById("pfVersion").value,
    status: document.getElementById("pfStatus").value,
    deadline: document.getElementById("pfDeadline").value,
    color: document.getElementById("pfColor").value,
    description: document.getElementById("pfDesc").value,
    notes_md: document.getElementById("pfNotes").value,
    progress: 0,
  };
  if (id) {
    await apiFetch(`/api/projects/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast("Đã cập nhật dự án!");
  } else {
    await apiFetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast("Đã tạo dự án mới!");
  }
  closeModal("projectModal");
  await refreshAllProjectDropdowns();
  loadProjects();
  loadDashboard();
}

async function archiveProject(id) {
  const res = await apiFetch(`/api/projects/${id}/archive`, { method: "POST" });
  showToast(res.status === "archived" ? "Đã đưa dự án vào Kho lưu trữ" : "Đã khôi phục dự án");
  await refreshAllProjectDropdowns();
  loadProjects();
  loadDashboard();
}

async function cloneProject(id) {
  const copy = await apiFetch(`/api/projects/${id}/clone`, { method: "POST" });
  showToast("Đã tạo phiên bản phát triển mới!", copy.title);
  await refreshAllProjectDropdowns();
  loadProjects();
}

async function deleteProject(id) {
  if (!confirm("Bạn có chắc muốn xóa dự án này? (Các video và file lưu trữ vẫn được giữ an toàn)")) return;
  await apiFetch(`/api/projects/${id}`, { method: "DELETE" });
  showToast("Đã xóa dự án");
  await refreshAllProjectDropdowns();
  loadProjects();
  loadDashboard();
}

async function openProjectDetail(id) {
  const p = await apiFetch(`/api/projects/${id}`);
  document.getElementById("pdHeaderTitle").textContent = `📂 ${p.title} (${p.version_tag || "v1.0"})`;
  const body = document.getElementById("projectDetailBody");
  body.innerHTML = `
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:16px;">
      <div class="card" style="background:var(--bg-input);">
        <div style="font-weight:700; margin-bottom:8px;">📝 Ghi chú & Tài liệu kỹ thuật dự án</div>
        <div style="white-space:pre-wrap; font-size:0.86rem; color:var(--text-secondary);">${escapeHtml(p.notes_md || "Chưa có ghi chú chi tiết.")}</div>
      </div>
      <div class="card" style="background:var(--bg-input);">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
          <span style="font-weight:700;">✅ Tác vụ thuộc dự án (${p.tasks.length})</span>
          <button class="btn btn-primary btn-sm" onclick="closeModal('projectDetailModal'); openTaskModal(${p.id})">+ Thêm việc</button>
        </div>
        <div class="item-list">
          ${p.tasks.map((t) => `<div class="list-row"><span>${t.status === "done" ? "✅" : "⏳"} ${escapeHtml(t.title)}</span><span class="badge prio-${t.priority}">${prioLabel(t.priority)}</span></div>`).join("") || `<div style="font-size:0.83rem; color:var(--text-muted);">Chưa có tác vụ.</div>`}
        </div>
      </div>
      <div class="card" style="background:var(--bg-input);">
        <div style="font-weight:700; margin-bottom:8px;">🎬 Video bài học liên quan (${p.videos.length})</div>
        <div class="item-list">
          ${p.videos.map((v) => `<div class="list-row" style="cursor:pointer;" onclick="closeModal('projectDetailModal'); openVideoClassroom(${v.id})"><span>▶️ ${escapeHtml(v.title)}</span><span class="badge prio-medium">${escapeHtml(v.platform)}</span></div>`).join("") || `<div style="font-size:0.83rem; color:var(--text-muted);">Chưa có video gắn với dự án này.</div>`}
        </div>
      </div>
      <div class="card" style="background:var(--bg-input);">
        <div style="font-weight:700; margin-bottom:8px;">📦 File đính kèm dự án (${p.files.length})</div>
        <div class="item-list">
          ${p.files.map((f) => `<div class="list-row" style="cursor:pointer;" onclick="closeModal('projectDetailModal'); openFilePreview(${f.id})"><span>📄 ${escapeHtml(f.name)}</span><span class="badge prio-low">${escapeHtml(f.file_ext)}</span></div>`).join("") || `<div style="font-size:0.83rem; color:var(--text-muted);">Chưa có file đính kèm.</div>`}
        </div>
      </div>
    </div>
  `;
  openModal("projectDetailModal");
}

// -------------------------
// TAB 3: TASKS & KANBAN
// -------------------------
const KANBAN_COLS = [
  { key: "todo", label: "📌 Cần làm" },
  { key: "in_progress", label: "⚡ Đang thực hiện" },
  { key: "review", label: "🔍 Kiểm tra / Ôn tập" },
  { key: "done", label: "✅ Hoàn thành" },
];

async function loadTasks() {
  const pid = document.getElementById("taskProjectFilter").value;
  const prio = document.getElementById("taskPriorityFilter").value;
  let url = `/api/tasks?priority=${encodeURIComponent(prio)}`;
  if (pid) url += `&project_id=${encodeURIComponent(pid)}`;
  const tasks = await apiFetch(url);

  const board = document.getElementById("kanbanBoard");
  board.innerHTML = KANBAN_COLS.map((col) => {
    const items = tasks.filter((t) => t.status === col.key);
    return `
      <div class="kanban-col">
        <div class="kanban-col-header">
          <span>${col.label}</span>
          <span class="nav-badge">${items.length}</span>
        </div>
        <div>
          ${items.map((t) => renderKanbanTaskCard(t)).join("")}
        </div>
      </div>
    `;
  }).join("");
}

function renderKanbanTaskCard(t) {
  const nextStatusMap = {
    todo: { st: "in_progress", label: "▶ Làm" },
    in_progress: { st: "review", label: "🔍 Duyệt" },
    review: { st: "done", label: "✓ Xong" },
    done: { st: "todo", label: "↺ Mở lại" },
  };
  const nxt = nextStatusMap[t.status] || nextStatusMap.todo;
  return `
    <div class="kanban-task">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span class="badge prio-${t.priority}">${prioLabel(t.priority)}</span>
        <span style="font-size:0.73rem; color:var(--text-muted);">${t.estimated_minutes || 30}p</span>
      </div>
      <div style="font-weight:600; font-size:0.9rem;">${escapeHtml(t.title)}</div>
      ${t.description ? `<div style="font-size:0.78rem; color:var(--text-secondary);">${escapeHtml(t.description)}</div>` : ""}
      <div style="font-size:0.75rem; color:var(--text-muted);">
        ${t.project_title ? `<div style="color:${escapeHtml(t.project_color || '#818cf8')}">● ${escapeHtml(t.project_title)}</div>` : ""}
        ${t.due_at ? `<div>⏰ Hạn: ${escapeHtml(t.due_at.replace("T", " "))}</div>` : ""}
      </div>
      <div style="display:flex; gap:6px; margin-top:4px;">
        <button class="btn btn-success btn-sm" onclick='changeTaskStatus(${JSON.stringify(t).replace(/'/g, "&#39;")}, "${nxt.st}")'>${nxt.label}</button>
        <button class="btn btn-secondary btn-sm" onclick='editTask(${JSON.stringify(t).replace(/'/g, "&#39;")})'>✏️</button>
        <button class="btn btn-danger btn-sm" onclick="deleteTask(${t.id})">🗑️</button>
      </div>
    </div>
  `;
}

function openTaskModal(defaultProjectId = "") {
  document.getElementById("taskModalTitle").textContent = "Thêm Tác vụ & Hẹn giờ nhắc";
  document.getElementById("tfId").value = "";
  document.getElementById("tfTitle").value = "";
  document.getElementById("tfProject").value = defaultProjectId || document.getElementById("taskProjectFilter").value || "";
  document.getElementById("tfStatus").value = "todo";
  document.getElementById("tfPriority").value = "medium";
  document.getElementById("tfDueAt").value = "";
  document.getElementById("tfEstMins").value = "30";
  document.getElementById("tfDesc").value = "";
  openModal("taskModal");
}

function editTask(t) {
  document.getElementById("taskModalTitle").textContent = "Chỉnh sửa Tác vụ";
  document.getElementById("tfId").value = t.id;
  document.getElementById("tfTitle").value = t.title;
  document.getElementById("tfProject").value = t.project_id || "";
  document.getElementById("tfStatus").value = t.status;
  document.getElementById("tfPriority").value = t.priority;
  document.getElementById("tfDueAt").value = t.due_at ? t.due_at.slice(0, 16) : "";
  document.getElementById("tfEstMins").value = t.estimated_minutes || 30;
  document.getElementById("tfDesc").value = t.description || "";
  openModal("taskModal");
}

async function submitTaskForm(e) {
  e.preventDefault();
  const id = document.getElementById("tfId").value;
  const pidVal = document.getElementById("tfProject").value;
  const payload = {
    project_id: pidVal ? Number(pidVal) : null,
    title: document.getElementById("tfTitle").value,
    status: document.getElementById("tfStatus").value,
    priority: document.getElementById("tfPriority").value,
    due_at: document.getElementById("tfDueAt").value,
    remind_at: document.getElementById("tfDueAt").value,
    estimated_minutes: Number(document.getElementById("tfEstMins").value) || 30,
    description: document.getElementById("tfDesc").value,
  };
  if (id) {
    await apiFetch(`/api/tasks/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast("Đã cập nhật tác vụ");
  } else {
    await apiFetch("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast("Đã tạo tác vụ mới!");
  }
  closeModal("taskModal");
  loadTasks();
  loadDashboard();
}

async function changeTaskStatus(t, newStatus) {
  await apiFetch(`/api/tasks/${t.id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...t, status: newStatus }),
  });
  loadTasks();
  loadDashboard();
}

async function quickCompleteTask(taskId) {
  const tasks = await apiFetch("/api/tasks");
  const found = tasks.find((x) => x.id === taskId);
  if (!found) return;
  await changeTaskStatus(found, "done");
  showToast("Tuyệt vời! Đã hoàn thành tác vụ ✓");
}

async function deleteTask(id) {
  if (!confirm("Xóa tác vụ này?")) return;
  await apiFetch(`/api/tasks/${id}`, { method: "DELETE" });
  loadTasks();
  loadDashboard();
}

// -------------------------
// TAB 4: VIDEO VAULT
// -------------------------
async function loadVideos() {
  const pid = document.getElementById("videoProjectFilter").value;
  const plat = document.getElementById("videoPlatformFilter").value;
  const q = document.getElementById("videoSearch").value;
  let url = `/api/videos?platform=${encodeURIComponent(plat)}&search=${encodeURIComponent(q)}`;
  if (pid) url += `&project_id=${encodeURIComponent(pid)}`;
  const videos = await apiFetch(url);

  const grid = document.getElementById("videosGrid");
  if (!videos.length) {
    grid.innerHTML = `<div class="card" style="grid-column:1/-1; text-align:center; color:var(--text-secondary);">Kho Video chưa có bài học nào khớp bộ lọc. Hãy tải video từ máy hoặc dán link YouTube / Facebook / TikTok!</div>`;
    return;
  }

  grid.innerHTML = videos.map((v) => {
    const hasOffline = Boolean(v.file_path);
    const dlIng = v.download_status === "downloading";
    const dlFail = v.download_status === "failed";
    return `
      <div class="card video-card">
        <div class="video-thumb" onclick="openVideoClassroom(${v.id})">
          ${v.thumbnail_url ? `<img src="${escapeHtml(v.thumbnail_url)}" alt="Thumb" />` : `<div style="font-size:2.4rem;">🎬</div>`}
          <span class="platform-pill">${escapeHtml(v.platform)}</span>
          ${hasOffline ? `<span class="offline-pill">💾 Đã lưu Offline (${formatBytes(v.file_size)})</span>` : ""}
          ${dlIng ? `<span class="offline-pill" style="background:#0284c7;">⬇️ Đang tải ${Math.round(v.download_progress)}%...</span>` : ""}
        </div>

        <div style="font-weight:700; font-size:0.96rem; cursor:pointer;" onclick="openVideoClassroom(${v.id})">
          ${v.completed ? "✅ " : ""}${escapeHtml(v.title)}
        </div>

        <div style="font-size:0.78rem; color:var(--text-secondary); flex:1;">
          ${v.project_title ? `<span style="color:${escapeHtml(v.project_color || '#818cf8')}">● ${escapeHtml(v.project_title)}</span> • ` : ""}
          📌 ${v.note_count || 0} ghi chú mốc giờ
          ${v.last_position_sec > 0 ? ` • Xem tới ${formatTimeSec(v.last_position_sec)}` : ""}
          ${dlFail ? `<div style="color:var(--danger); margin-top:4px;">⚠️ Tải offline lỗi: ${escapeHtml(v.download_error)}</div>` : ""}
        </div>

        <div style="display:flex; flex-wrap:wrap; gap:6px;">
          <button class="btn btn-primary btn-sm" onclick="openVideoClassroom(${v.id})">▶️ Mở học</button>
          ${(!hasOffline && v.source_url && !dlIng) ? `<button class="btn btn-secondary btn-sm" onclick="downloadVideoOffline(${v.id})">⬇️ Lưu về ổ cứng</button>` : ""}
          ${hasOffline ? `<a class="btn btn-secondary btn-sm" href="/api/videos/${v.id}/file">💾 Tải file</a>` : ""}
          ${v.source_url ? `<a class="btn btn-secondary btn-sm" href="${escapeHtml(v.source_url)}" target="_blank" rel="noopener">↗ Nguồn</a>` : ""}
          <button class="btn btn-danger btn-sm" style="margin-left:auto;" onclick="deleteVideo(${v.id})">🗑️</button>
        </div>
      </div>
    `;
  }).join("");
}

function openVideoUploadModal() {
  document.getElementById("vuFile").value = "";
  document.getElementById("vuTitle").value = "";
  document.getElementById("vuTags").value = "";
  document.getElementById("vuDesc").value = "";
  document.getElementById("vuProgressWrap").style.display = "none";
  openModal("videoUploadModal");
}

function submitVideoUpload(e) {
  e.preventDefault();
  const fileInput = document.getElementById("vuFile");
  if (!fileInput.files.length) return;

  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  fd.append("title", document.getElementById("vuTitle").value);
  fd.append("project_id", document.getElementById("vuProject").value);
  fd.append("tags", document.getElementById("vuTags").value);
  fd.append("description", document.getElementById("vuDesc").value);

  const progWrap = document.getElementById("vuProgressWrap");
  const progBar = document.getElementById("vuProgressBar");
  const progTxt = document.getElementById("vuProgressText");
  const btn = document.getElementById("btnVuSubmit");
  progWrap.style.display = "block";
  btn.disabled = true;

  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/videos/upload");
  xhr.upload.onprogress = (ev) => {
    if (ev.lengthComputable) {
      const pct = Math.round((ev.loaded / ev.total) * 100);
      progBar.style.width = `${pct}%`;
      progTxt.textContent = `Đang tải lên ổ F: ${pct}% (${formatBytes(ev.loaded)} / ${formatBytes(ev.total)})`;
    }
  };
  xhr.onload = () => {
    btn.disabled = false;
    if (xhr.status >= 200 && xhr.status < 300) {
      showToast("Đã tải video lên Kho lưu trữ thành công!");
      closeModal("videoUploadModal");
      loadVideos();
      loadDashboard();
    } else {
      showToast("Lỗi tải video", xhr.responseText);
    }
  };
  xhr.onerror = () => {
    btn.disabled = false;
    showToast("Lỗi kết nối khi tải video");
  };
  xhr.send(fd);
}

function openVideoLinkModal() {
  document.getElementById("vlUrl").value = "";
  document.getElementById("vlTitle").value = "";
  document.getElementById("vlTags").value = "";
  document.getElementById("vlDesc").value = "";
  document.getElementById("vlDownloadOffline").checked = false;
  openModal("videoLinkModal");
}

async function submitVideoLink(e) {
  e.preventDefault();
  const btn = document.getElementById("btnVlSubmit");
  btn.disabled = true;
  btn.textContent = "Đang xử lí link...";
  try {
    const dlOffline = document.getElementById("vlDownloadOffline").checked;
    await apiFetch("/api/videos/link", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: document.getElementById("vlUrl").value,
        title: document.getElementById("vlTitle").value,
        project_id: document.getElementById("vlProject").value ? Number(document.getElementById("vlProject").value) : null,
        tags: document.getElementById("vlTags").value,
        description: document.getElementById("vlDesc").value,
        download_offline: dlOffline,
      }),
    });
    showToast(
      dlOffline ? "Đã thêm video & đang tải bản Offline về ổ F!" : "Đã lưu liên kết video vào Kho học tập!"
    );
    closeModal("videoLinkModal");
    loadVideos();
    loadDashboard();
  } catch (err) {
    showToast("Không thể thêm link video", err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "➕ Lưu vào Kho Video";
  }
}

async function downloadVideoOffline(videoId) {
  await apiFetch(`/api/videos/${videoId}/download-offline`, { method: "POST" });
  showToast("Đang tải video về ổ cứng F: bằng yt-dlp...", "Hệ thống sẽ bật thông báo ngay khi tải xong!");
  loadVideos();
}

async function deleteVideo(id) {
  if (!confirm("Xóa bài học video này khỏi kho lưu trữ?")) return;
  await apiFetch(`/api/videos/${id}`, { method: "DELETE" });
  showToast("Đã xóa video");
  loadVideos();
  loadDashboard();
}

// Video Classroom Modal
async function openVideoClassroom(videoId) {
  const v = await apiFetch(`/api/videos/${videoId}`);
  activeVideo = v;
  document.getElementById("vpTitle").textContent = `🎬 ${v.title}`;
  document.getElementById("vpAISummary").textContent = v.ai_summary || "Bấm nút '✨ Tạo tóm tắt AI' để Gemini tổng hợp nội dung trọng tâm & bài tập thực hành.";

  const stage = document.getElementById("vpStage");
  const leftCtrl = document.getElementById("vpControlsLeft");
  const rightCtrl = document.getElementById("vpControlsRight");

  clearInterval(videoSaveInterval);

  if (v.file_path) {
    stage.innerHTML = `<video id="html5LessonPlayer" controls playsinline src="/api/videos/${v.id}/stream"></video>`;
    const player = document.getElementById("html5LessonPlayer");
    player.addEventListener("loadedmetadata", () => {
      if (v.last_position_sec > 2 && v.last_position_sec < (player.duration || 999999) - 3) {
        player.currentTime = v.last_position_sec;
      }
    });
    videoSaveInterval = setInterval(() => {
      if (player && !player.paused) {
        apiFetch(`/api/videos/${v.id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            last_position_sec: Math.floor(player.currentTime),
            duration_sec: Math.floor(player.duration || 0),
          }),
        }).catch(() => {});
      }
    }, 8000);

    leftCtrl.innerHTML = `
      <span style="font-size:0.8rem; color:var(--text-secondary);">Tốc độ:</span>
      ${[0.75, 1, 1.25, 1.5, 2].map((sp) => `<button class="btn btn-secondary btn-sm" onclick="setPlaybackRate(${sp})">${sp}x</button>`).join("")}
    `;
  } else if (v.embed_url) {
    stage.innerHTML = `<iframe src="${escapeHtml(v.embed_url)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe>`;
    leftCtrl.innerHTML = `<span style="font-size:0.8rem; color:var(--text-secondary);">Đang phát qua trình nhúng ${escapeHtml(v.platform.toUpperCase())}. Tải về ổ cứng nếu muốn xem Offline & điều chỉnh tốc độ chi tiết.</span>`;
  } else {
    stage.innerHTML = `
      <div style="height:100%; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:12px; color:#fff; padding:20px; text-align:center;">
        <div>Nền tảng này hạn chế nhúng trực tiếp hoặc video là liên kết riêng tư.</div>
        <div style="display:flex; gap:10px;">
          <a class="btn btn-primary" href="${escapeHtml(v.source_url)}" target="_blank" rel="noopener">↗ Mở xem trên trang gốc</a>
          <button class="btn btn-success" onclick="downloadVideoOffline(${v.id}); closeVideoClassroom();">⬇️ Tải về ổ cứng F: để xem trực tiếp</button>
        </div>
      </div>
    `;
    leftCtrl.innerHTML = "";
  }

  rightCtrl.innerHTML = `
    ${!v.file_path && v.source_url ? `<button class="btn btn-secondary btn-sm" onclick="downloadVideoOffline(${v.id})">⬇️ Tải bản Offline</button>` : ""}
    ${v.file_path ? `<a class="btn btn-secondary btn-sm" href="/api/videos/${v.id}/file">💾 Tải file về máy</a>` : ""}
    <button class="btn ${v.completed ? "btn-success" : "btn-secondary"} btn-sm" onclick="toggleVideoCompleted(${v.id}, ${v.completed ? 0 : 1})">
      ${v.completed ? "✅ Đã học xong" : "☐ Đánh dấu hoàn thành"}
    </button>
  `;

  renderVideoNotes(v.notes || []);
  openModal("videoPlayerModal");
}

function closeVideoClassroom() {
  clearInterval(videoSaveInterval);
  const player = document.getElementById("html5LessonPlayer");
  if (player && activeVideo) {
    apiFetch(`/api/videos/${activeVideo.id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ last_position_sec: Math.floor(player.currentTime) }),
    }).catch(() => {});
    player.pause();
  }
  document.getElementById("vpStage").innerHTML = "";
  closeModal("videoPlayerModal");
  if (currentTab === "videos") loadVideos();
  if (currentTab === "dashboard") loadDashboard();
}

function setPlaybackRate(rate) {
  const player = document.getElementById("html5LessonPlayer");
  if (player) player.playbackRate = rate;
}

function captureCurrentVideoTimestamp() {
  const player = document.getElementById("html5LessonPlayer");
  if (player) {
    document.getElementById("vnTimeStr").value = formatTimeSec(player.currentTime);
  }
}

function seekToVideoNote(sec) {
  const player = document.getElementById("html5LessonPlayer");
  if (player) {
    player.currentTime = sec;
    player.play();
  } else {
    showToast(`Mốc ghi chú: ${formatTimeSec(sec)}`, "Tải video về chế độ Offline để tua tự động chỉ với 1 chạm.");
  }
}

function renderVideoNotes(notes) {
  const list = document.getElementById("vpNotesList");
  if (!notes.length) {
    list.innerHTML = `<div style="font-size:0.82rem; color:var(--text-muted);">Chưa có ghi chú mốc thời gian nào.</div>`;
    return;
  }
  list.innerHTML = notes.map((n) => `
    <div class="list-row">
      <div style="display:flex; gap:8px; align-items:flex-start;">
        <button class="btn btn-primary btn-sm" onclick="seekToVideoNote(${n.timestamp_sec})">${formatTimeSec(n.timestamp_sec)}</button>
        <span style="font-size:0.85rem;">${escapeHtml(n.content)}</span>
      </div>
      <button class="btn btn-danger btn-sm" onclick="deleteVideoNote(${n.id})">✕</button>
    </div>
  `).join("");
}

async function submitVideoNote(e) {
  e.preventDefault();
  if (!activeVideo) return;
  const sec = parseTimeStr(document.getElementById("vnTimeStr").value);
  const content = document.getElementById("vnContent").value;
  await apiFetch(`/api/videos/${activeVideo.id}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ timestamp_sec: sec, content }),
  });
  document.getElementById("vnContent").value = "";
  const refreshed = await apiFetch(`/api/videos/${activeVideo.id}`);
  renderVideoNotes(refreshed.notes || []);
}

async function deleteVideoNote(noteId) {
  if (!activeVideo) return;
  await apiFetch(`/api/video-notes/${noteId}`, { method: "DELETE" });
  const refreshed = await apiFetch(`/api/videos/${activeVideo.id}`);
  renderVideoNotes(refreshed.notes || []);
}

async function toggleVideoCompleted(videoId, newVal) {
  await apiFetch(`/api/videos/${videoId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ completed: newVal }),
  });
  openVideoClassroom(videoId);
}

async function summarizeActiveVideo() {
  if (!activeVideo) return;
  const btn = document.getElementById("btnVpSummarize");
  const box = document.getElementById("vpAISummary");
  btn.disabled = true;
  btn.textContent = "Đang phân tích...";
  box.textContent = "Gemini AI đang tổng hợp nội dung bài học...";
  try {
    const res = await apiFetch(`/api/videos/${activeVideo.id}/ai-summarize`, { method: "POST" });
    box.textContent = res.ai_summary;
  } catch (err) {
    box.textContent = "Lỗi tóm tắt: " + err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ Tạo tóm tắt AI";
  }
}

// -------------------------
// TAB 5: FILE VAULT & CNC PREVIEW
// -------------------------
const FILE_CAT_ICONS = {
  cad: "📐 CAD / Inventor",
  "3d": "🛋️ 3D / Nội thất",
  cnc: "⚙️ CNC G-code",
  image: "🖼️ Ảnh Render",
  document: "📄 Tài liệu",
  code: "💻 Code / Ghi chú",
  other: "📁 File khác",
};

async function loadFiles() {
  const pid = document.getElementById("fileProjectFilter").value;
  const cat = document.getElementById("fileCategoryFilter").value;
  const q = document.getElementById("fileSearch").value;
  let url = `/api/files?category=${encodeURIComponent(cat)}&search=${encodeURIComponent(q)}`;
  if (pid) url += `&project_id=${encodeURIComponent(pid)}`;
  const files = await apiFetch(url);

  const grid = document.getElementById("filesGrid");
  if (!files.length) {
    grid.innerHTML = `<div class="card" style="grid-column:1/-1; text-align:center; color:var(--text-secondary);">Kho File chưa có tài liệu nào khớp bộ lọc. Hãy tải file thiết kế, G-code, PDF hoặc ảnh render lên!</div>`;
    return;
  }

  grid.innerHTML = files.map((f) => `
    <div class="card file-card">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span class="badge prio-medium">${FILE_CAT_ICONS[f.category] || "📁 File"}</span>
        <span class="badge prio-low">${escapeHtml(f.version_note || "v1.0")} • ${formatBytes(f.file_size)}</span>
      </div>
      <div style="font-weight:700; font-size:0.97rem; cursor:pointer;" onclick="openFilePreview(${f.id})">
        ${escapeHtml(f.name)}
      </div>
      <div style="font-size:0.8rem; color:var(--text-secondary); flex:1;">
        <div>Tên gốc: <code>${escapeHtml(f.original_name)}</code></div>
        ${f.project_title ? `<div style="color:${escapeHtml(f.project_color || '#818cf8')}; margin-top:3px;">● ${escapeHtml(f.project_title)}</div>` : ""}
        ${f.description ? `<div style="margin-top:4px;">${escapeHtml(f.description)}</div>` : ""}
      </div>
      <div style="display:flex; gap:8px; padding-top:6px; border-top:1px solid var(--border-color);">
        <button class="btn btn-primary btn-sm" onclick="openFilePreview(${f.id})">👁️ Xem trước</button>
        <a class="btn btn-secondary btn-sm" href="/api/files/${f.id}/raw?download=true">⬇️ Tải về</a>
        <button class="btn btn-danger btn-sm" style="margin-left:auto;" onclick="deleteFileItem(${f.id})">🗑️</button>
      </div>
    </div>
  `).join("");
}

function openFileUploadModal() {
  document.getElementById("fuFile").value = "";
  document.getElementById("fuName").value = "";
  document.getElementById("fuVersion").value = "v1.0";
  document.getElementById("fuDesc").value = "";
  openModal("fileUploadModal");
}

async function submitFileUpload(e) {
  e.preventDefault();
  const fi = document.getElementById("fuFile");
  if (!fi.files.length) return;
  const btn = document.getElementById("btnFuSubmit");
  btn.disabled = true;
  btn.textContent = "Đang tải lên...";
  try {
    const fd = new FormData();
    fd.append("file", fi.files[0]);
    fd.append("name", document.getElementById("fuName").value);
    fd.append("version_note", document.getElementById("fuVersion").value);
    fd.append("project_id", document.getElementById("fuProject").value);
    fd.append("description", document.getElementById("fuDesc").value);
    await apiFetch("/api/files/upload", { method: "POST", body: fd });
    showToast("Đã lưu file vào Kho lưu trữ!");
    closeModal("fileUploadModal");
    loadFiles();
    loadDashboard();
  } catch (err) {
    showToast("Lỗi tải file", err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "⬆️ Tải lên Kho File";
  }
}

async function deleteFileItem(id) {
  if (!confirm("Xóa file này khỏi Kho lưu trữ?")) return;
  await apiFetch(`/api/files/${id}`, { method: "DELETE" });
  showToast("Đã xóa file");
  loadFiles();
  loadDashboard();
}

async function openFilePreview(fileId) {
  const res = await apiFetch(`/api/files/${fileId}/preview`);
  const f = res.file;
  const p = res.preview;

  document.getElementById("fpTitle").textContent = `📄 ${f.name} (${f.version_note})`;
  document.getElementById("fpDownloadBtn").href = `/api/files/${f.id}/raw?download=true`;
  const body = document.getElementById("fpBody");

  if (p.preview_type === "image") {
    body.innerHTML = `<div style="text-align:center;"><img src="/api/files/${f.id}/raw" style="max-width:100%; max-height:72vh; border-radius:10px;" /></div>`;
  } else if (p.preview_type === "pdf") {
    body.innerHTML = `<iframe src="/api/files/${f.id}/raw" style="width:100%; height:72vh; border:none; border-radius:10px;"></iframe>`;
  } else if (p.preview_type === "cnc") {
    const g = p.gcode_analysis;
    activeGcodeData = g;
    body.innerHTML = `
      <div class="gcode-canvas-wrap">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
          <div style="font-size:0.82rem; color:#cbd5e1;">
            ⚙️ <strong>Mô phỏng đường dao CNC:</strong>
            <span style="color:#38bdf8;">━ Cắt G1/G2/G3 (${g.cut_moves} lệnh)</span> •
            <span style="color:#f59e0b;">┅ Chạy nhanh G0 (${g.rapid_moves} lệnh)</span> •
            Hành trình X[${g.bounds.min_x}..${g.bounds.max_x}] Y[${g.bounds.min_y}..${g.bounds.max_y}] Z[${g.bounds.min_z}..${g.bounds.max_z}] mm
            ${g.max_spindle_rpm ? ` • S${g.max_spindle_rpm}` : ""} ${g.max_feed_rate ? ` • F${g.max_feed_rate}` : ""}
          </div>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-secondary btn-sm" onclick="gcodeView3D=false; drawGcodeToolpath();">Mặt phẳng 2D (XY)</button>
            <button class="btn btn-primary btn-sm" onclick="gcodeView3D=true; drawGcodeToolpath();">Phối cảnh 3D (XYZ)</button>
          </div>
        </div>
        <canvas id="gcodeCanvas" width="980" height="320"></canvas>
      </div>
      <div class="code-viewer">${escapeHtml(p.content)}</div>
    `;
    setTimeout(drawGcodeToolpath, 50);
  } else if (p.preview_type === "text") {
    body.innerHTML = `<div class="code-viewer">${escapeHtml(p.content)}</div>`;
  } else if (p.preview_type === "stl_meta") {
    body.innerHTML = `
      <div class="card" style="text-align:center; padding:32px;">
        <div style="font-size:2.6rem;">🧊</div>
        <h3 style="margin:10px 0;">Mô hình Lưới 3D STL (${escapeHtml(p.stl_info.format)})</h3>
        <p style="color:var(--text-secondary);">Số lượng mặt tam giác (Triangles): <strong>${p.stl_info.triangles.toLocaleString()}</strong></p>
        <p style="color:var(--text-muted); margin-top:8px;">Dung lượng: ${formatBytes(f.file_size)} • Bấm "Tải file gốc" để mở trực tiếp trên Inventor / 3ds Max / phần mềm CAM.</p>
      </div>
    `;
  } else {
    body.innerHTML = `
      <div class="card" style="text-align:center; padding:32px;">
        <div style="font-size:2.5rem;">📐</div>
        <h3 style="margin:10px 0;">${escapeHtml(f.original_name)}</h3>
        <p style="color:var(--text-secondary);">${escapeHtml(p.message || "")}</p>
        <p style="color:var(--text-muted); margin-top:8px;">Phiên bản: ${escapeHtml(f.version_note)} • Kích thước: ${formatBytes(f.file_size)}</p>
      </div>
    `;
  }

  openModal("filePreviewModal");
}

function drawGcodeToolpath() {
  const canvas = document.getElementById("gcodeCanvas");
  if (!canvas || !activeGcodeData) return;
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);

  // Subtle grid
  ctx.strokeStyle = "rgba(148, 163, 184, 0.1)";
  ctx.lineWidth = 1;
  for (let gx = 0; gx < W; gx += 40) {
    ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, H); ctx.stroke();
  }
  for (let gy = 0; gy < H; gy += 40) {
    ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke();
  }

  const segs = activeGcodeData.segments || [];
  if (!segs.length) return;

  const projectPt = (x, y, z) => {
    if (!gcodeView3D) {
      return { px: x, py: -y };
    }
    // Clean isometric projection
    const isoX = (x - y) * 0.866;
    const isoY = (x + y) * 0.42 - z * 1.1;
    return { px: isoX, py: -isoY };
  };

  let minPX = Infinity, maxPX = -Infinity, minPY = Infinity, maxPY = -Infinity;
  for (const s of segs) {
    for (const pt of [projectPt(s.x1, s.y1, s.z1), projectPt(s.x2, s.y2, s.z2)]) {
      minPX = Math.min(minPX, pt.px);
      maxPX = Math.max(maxPX, pt.px);
      minPY = Math.min(minPY, pt.py);
      maxPY = Math.max(maxPY, pt.py);
    }
  }

  const spanX = Math.max(1, maxPX - minPX);
  const spanY = Math.max(1, maxPY - minPY);
  const pad = 34;
  const scale = Math.min((W - pad * 2) / spanX, (H - pad * 2) / spanY);
  const offsetX = (W - spanX * scale) / 2 - minPX * scale;
  const offsetY = (H - spanY * scale) / 2 - minPY * scale;

  for (const s of segs) {
    const p1 = projectPt(s.x1, s.y1, s.z1);
    const p2 = projectPt(s.x2, s.y2, s.z2);
    ctx.beginPath();
    if (s.rapid) {
      ctx.setLineDash([5, 5]);
      ctx.strokeStyle = "rgba(245, 158, 11, 0.75)";
      ctx.lineWidth = 1.2;
    } else {
      ctx.setLineDash([]);
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2.0;
    }
    ctx.moveTo(p1.px * scale + offsetX, p1.py * scale + offsetY);
    ctx.lineTo(p2.px * scale + offsetX, p2.py * scale + offsetY);
    ctx.stroke();
  }
  ctx.setLineDash([]);
}

// -------------------------
// TAB 6: NOTIFICATIONS
// -------------------------
async function loadNotifications() {
  const list = await apiFetch("/api/notifications");
  const container = document.getElementById("notificationsList");
  if (!list.length) {
    container.innerHTML = `<div style="color:var(--text-muted); font-size:0.86rem;">Chưa có thông báo nào.</div>`;
    return;
  }
  container.innerHTML = list.map((n) => `
    <div class="list-row" style="opacity:${n.is_read ? 0.68 : 1}; border-left: 4px solid ${n.level === "urgent" ? "var(--danger)" : n.level === "warning" ? "var(--warning)" : "var(--accent)"}">
      <div>
        <div style="font-weight:700; font-size:0.9rem;">${escapeHtml(n.title)}</div>
        <div style="font-size:0.83rem; color:var(--text-secondary); margin-top:2px;">${escapeHtml(n.body)}</div>
        <div style="font-size:0.73rem; color:var(--text-muted); margin-top:4px;">🕒 ${escapeHtml(n.created_at.replace("T", " "))}</div>
      </div>
      ${!n.is_read ? `<button class="btn btn-secondary btn-sm" onclick="markNotifRead(${n.id})">Đã xem</button>` : ""}
    </div>
  `).join("");
}

async function markNotifRead(id) {
  await apiFetch(`/api/notifications/${id}/read`, { method: "POST" });
  loadNotifications();
  loadDashboard();
}

async function markAllNotifsRead() {
  await apiFetch("/api/notifications/read-all", { method: "POST" });
  loadNotifications();
  loadDashboard();
}

// -------------------------
// TAB 7: SETTINGS & BACKUP
// -------------------------
async function loadSettingsTab() {
  const [settings, sys] = await Promise.all([
    apiFetch("/api/settings"),
    apiFetch("/api/system-info"),
  ]);

  const statusEl = document.getElementById("geminiKeyStatus");
  if (settings.has_gemini_key) {
    statusEl.innerHTML = `<span style="color:var(--success); font-weight:700;">✅ Đã kết nối khóa Gemini API (${escapeHtml(settings.gemini_api_key_masked)})</span>`;
  } else {
    statusEl.innerHTML = `<span style="color:var(--warning); font-weight:600;">⚠️ Chưa nhập khóa Gemini API (Đang dùng chế độ Trợ lí Offline cơ bản)</span>`;
  }

  document.getElementById("setGeminiKey").value = "";
  document.getElementById("setGeminiModel").value = settings.gemini_model || "gemini-2.5-flash";
  document.getElementById("setDailyGoal").value = settings.daily_goal_minutes || "90";
  document.getElementById("setNotifyBefore").value = settings.notify_before_minutes || "30";
  document.getElementById("setOSNotifEnabled").value = settings.os_notifications_enabled || "true";

  document.getElementById("sysDataDir").textContent = sys.data_dir;
  document.getElementById("sysVideoSize").textContent = `${sys.videos_size_mb} MB`;
  document.getElementById("sysFileSize").textContent = `${sys.files_size_mb} MB`;
  document.getElementById("sysLanUrls").innerHTML = sys.lan_urls.length
    ? sys.lan_urls.map((u) => `<div><a href="${u}" target="_blank" style="color:var(--info);">${u}</a></div>`).join("")
    : "Đang chạy ở chế độ Localhost (http://localhost:8000)";
}

async function saveSettings() {
  const keyInput = document.getElementById("setGeminiKey").value.trim();
  const payload = {
    gemini_model: document.getElementById("setGeminiModel").value,
    daily_goal_minutes: document.getElementById("setDailyGoal").value,
    notify_before_minutes: document.getElementById("setNotifyBefore").value,
    os_notifications_enabled: document.getElementById("setOSNotifEnabled").value,
  };
  if (keyInput) {
    payload.gemini_api_key = keyInput;
  }
  await apiFetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ settings: payload }),
  });
  showToast("Đã lưu cài đặt hệ thống!");
  loadSettingsTab();
  loadDashboard();
}

async function clearGeminiKey() {
  if (!confirm("Xóa khóa Gemini API đã lưu trên máy này?")) return;
  await apiFetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ settings: { gemini_api_key: "__CLEAR__" } }),
  });
  showToast("Đã xóa khóa API");
  loadSettingsTab();
}

async function importBackupZip(input) {
  if (!input.files.length) return;
  if (!confirm("Khôi phục dữ liệu từ gói ZIP này sẽ ghi đè dữ liệu hiện tại (bản cũ vẫn được tự động backup dự phòng). Tiếp tục?")) {
    input.value = "";
    return;
  }
  const fd = new FormData();
  fd.append("file", input.files[0]);
  try {
    await apiFetch("/api/backup/import", { method: "POST", body: fd });
    showToast("Khôi phục dữ liệu thành công!");
    await refreshAllProjectDropdowns();
    loadDashboard();
    loadSettingsTab();
  } catch (err) {
    showToast("Lỗi khôi phục gói sao lưu", err.message);
  }
  input.value = "";
}

async function resetDemoData() {
  if (!confirm("Bạn có chắc muốn xóa toàn bộ dự án, tác vụ và dữ liệu mẫu để bắt đầu trang trắng?")) return;
  await apiFetch("/api/backup/reset-data", { method: "POST" });
  showToast("Đã làm mới toàn bộ không gian làm việc!");
  await refreshAllProjectDropdowns();
  switchTab("dashboard");
}

// -------------------------
// GEMINI AI AGENT DRAWER
// -------------------------
function toggleAIDrawer(forceOpen = null) {
  const drawer = document.getElementById("aiDrawer");
  if (forceOpen === true) drawer.classList.add("open");
  else if (forceOpen === false) drawer.classList.remove("open");
  else drawer.classList.toggle("open");
}

async function loadAIChatHistory() {
  const msgs = await apiFetch("/api/ai/history");
  const box = document.getElementById("aiMessages");
  if (!msgs.length) {
    box.innerHTML = `
      <div class="chat-bubble chat-assistant">Xin chào! Tôi là <strong>Gemini AI Agent</strong> quản lí học tập & dự án của bạn.
Bạn có thể nhờ tôi:
• Tạo dự án mới & tự động chia lộ trình tác vụ
• Kiểm tra việc gấp hôm nay & bắn thông báo nhắc nhở
• Hỗ trợ kiến thức CAD/Inventor, 3ds Max, G-code CNC, Tiếng Trung, Tiếng Anh & Lập trình!</div>
    `;
    return;
  }
  box.innerHTML = msgs.map((m) => renderChatBubble(m.role, m.content, m.actions || [])).join("");
  box.scrollTop = box.scrollHeight;
}

function renderChatBubble(role, content, actions = []) {
  const cls = role === "user" ? "chat-user" : "chat-assistant";
  const chips = (actions || []).map((a) => `<span class="action-chip">⚡ ${escapeHtml(a)}</span>`).join("");
  return `<div class="chat-bubble ${cls}">${escapeHtml(content)}${chips ? `<div>${chips}</div>` : ""}</div>`;
}

function sendQuickPrompt(text) {
  document.getElementById("aiInput").value = text;
  document.getElementById("aiInput").form.requestSubmit();
}

async function handleAIChatSubmit(e) {
  e.preventDefault();
  const inp = document.getElementById("aiInput");
  const msg = inp.value.trim();
  if (!msg) return;
  inp.value = "";

  const box = document.getElementById("aiMessages");
  box.insertAdjacentHTML("beforeend", renderChatBubble("user", msg));
  const loadingId = "ai-load-" + Date.now();
  box.insertAdjacentHTML("beforeend", `<div class="chat-bubble chat-assistant" id="${loadingId}">⏳ AI Agent đang xử lí...</div>`);
  box.scrollTop = box.scrollHeight;

  const btn = document.getElementById("btnAISend");
  btn.disabled = true;
  try {
    const res = await apiFetch("/api/ai/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg }),
    });
    document.getElementById(loadingId)?.remove();
    box.insertAdjacentHTML("beforeend", renderChatBubble("assistant", res.reply, res.actions || []));
    box.scrollTop = box.scrollHeight;

    document.getElementById("aiModeSubtitle").textContent =
      res.mode === "offline" ? "Chế độ Offline (Nhập Gemini Key ở Cài đặt để mở khóa AI)" : `Đang chạy: ${res.mode}`;

    if (res.actions && res.actions.length > 0) {
      await refreshAllProjectDropdowns();
      loadDashboard();
      if (currentTab === "projects") loadProjects();
      if (currentTab === "tasks") loadTasks();
      await pollPendingOSNotifications();
    }
  } catch (err) {
    document.getElementById(loadingId)?.remove();
    box.insertAdjacentHTML("beforeend", renderChatBubble("assistant", "⚠️ Lỗi: " + err.message));
  } finally {
    btn.disabled = false;
  }
}

async function clearAIChat() {
  await apiFetch("/api/ai/history", { method: "DELETE" });
  loadAIChatHistory();
}
