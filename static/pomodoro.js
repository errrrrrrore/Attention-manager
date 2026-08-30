/**
 * 番茄钟前端逻辑
 */

const STORAGE_KEY = "pomodoro_timer_state";

// ========== 状态 ==========
let currentTask = null;    // { id, title, totalSeconds, remainingSeconds, running, timerId }

// ========== localStorage 持久化 ==========
function saveTimerState() {
    if (!currentTask) return;
    const toSave = {
        id: currentTask.id,
        title: currentTask.title,
        totalSeconds: currentTask.totalSeconds,
        remainingSeconds: currentTask.remainingSeconds,
        running: currentTask.running,
        savedAt: Date.now(),   // 关键！用于恢复时计算已流逝的秒数
    };
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(toSave)); } catch (e) {}
}

function clearTimerState() {
    try { localStorage.removeItem(STORAGE_KEY); } catch (e) {}
}

function restoreTimerState() {
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (!raw) return;
        const saved = JSON.parse(raw);
        if (!saved || !saved.id) return;

        let remaining;
        if (saved.running) {
            // 运行中 — 用 "墙钟流逝" 修正剩余时间
            const elapsed = Math.floor((Date.now() - saved.savedAt) / 1000);
            remaining = saved.remainingSeconds - elapsed;
        } else {
            // 暂停中 — 原剩余时间不变
            remaining = saved.remainingSeconds;
        }
        const stillRunning = !!saved.running && remaining > 0;

        currentTask = {
            id: saved.id,
            title: saved.title,
            totalSeconds: saved.totalSeconds,
            remainingSeconds: Math.max(0, remaining),
            running: stillRunning,
        };

        showTimerPanel();
        renderTimerDisplay();

        if (saved.running && remaining <= 0) {
            // 运行中关闭期间倒计时已走完 — 自动完成，发 API 并提示
            clearTimerState();
            playBeep();
            alert("🍅 时间到！");
            fetch(`/api/tasks/${currentTask.id}/complete`, { method: "POST" })
                .finally(() => { resetTimerState(); loadTasks(); });
        } else if (stillRunning) {
            // 恢复倒计时
            currentTask.timerId = setInterval(tick, 1000);
        } else if (!saved.running) {
            // 暂停中 — 显示面板但不启动计时
            document.getElementById("btn-toggle").textContent = "继续";
        }

    } catch (e) {
        console.warn("恢复计时器状态失败:", e);
        clearTimerState();
    }
}

// ========== 页面加载 ==========
document.addEventListener("DOMContentLoaded", () => {
    loadTasks();
    document.getElementById("add-form").addEventListener("submit", onAddTask);
    document.getElementById("btn-toggle").addEventListener("click", toggleTimer);
    document.getElementById("btn-finish").addEventListener("click", finishTimer);
    document.getElementById("btn-cancel").addEventListener("click", cancelTimer);
    restoreTimerState();   // 最后尝试恢复之前的计时器
});

// ========== 数据加载 ==========
async function loadTasks() {
    const res = await fetch("/api/tasks");
    const data = await res.json();
    renderTasks(data.active, "active-list", true);
    renderTasks(data.completed, "completed-list", false);
    document.getElementById("active-count").textContent = data.active.length;
    document.getElementById("completed-count").textContent = data.completed.length;
}

function renderTasks(tasks, containerId, showStart) {
    const el = document.getElementById(containerId);
    el.innerHTML = "";
    if (!tasks.length) {
        el.innerHTML = `<div class="empty-state">暂无任务</div>`;
        return;
    }
    tasks.forEach(t => {
        const item = document.createElement("div");
        item.className = `task-item ${showStart ? "" : "done"}`;
        item.innerHTML = `
            <div class="task-title">${escapeHtml(t.title)}</div>
            <div class="task-meta">
                ⏱ ${escapeHtml(String(t.estimated_minutes))}分钟
                ${!showStart ? `　🍅 ×${escapeHtml(String(t.pomodoro_count))}` : ""}
            </div>
            ${showStart ? `<button class="btn btn-primary" data-action="start" data-id="${escapeHtml(String(t.id))}">开始</button>` : ""}
            <button class="btn btn-danger" data-action="delete" data-id="${escapeHtml(String(t.id))}">删除</button>
        `;
        el.appendChild(item);
    });

    // 绑定事件
    el.querySelectorAll("[data-action]").forEach(btn => {
        btn.addEventListener("click", () => {
            const id = parseInt(btn.dataset.id, 10);
            const action = btn.dataset.action;
            if (action === "start") startTimer(id);
            else if (action === "delete") deleteTask(id);
        });
    });
}

// ========== 添加任务 ==========
async function onAddTask(e) {
    e.preventDefault();
    const title = document.getElementById("task-title").value.trim();
    const minutes = parseInt(document.getElementById("task-minutes").value, 10) || 25;
    if (!title) return;
    await fetch("/api/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, minutes }),
    });
    document.getElementById("task-title").value = "";
    document.getElementById("task-minutes").value = 25;
    loadTasks();
}

// ========== 删除任务 ==========
async function deleteTask(id) {
    if (!confirm("确定删除这个任务吗？")) return;
    await fetch(`/api/tasks/${id}`, { method: "DELETE" });
    loadTasks();
}

// ========== 计时器 ==========
async function startTimer(taskId) {
    if (currentTask) {
        alert("当前已有计时任务，请先完成或放弃。");
        return;
    }

    // 从 DOM 里找预估时长
    const btn = document.querySelector(`[data-action="start"][data-id="${taskId}"]`);
    if (!btn) return;
    const item = btn.closest(".task-item");
    const metaText = item.querySelector(".task-meta").textContent;
    const m = metaText.match(/⏱\s*(\d+)/);
    const minutes = m ? parseInt(m[1], 10) : 25;
    const title = item.querySelector(".task-title").textContent;

    const totalSeconds = minutes * 60;
    currentTask = {
        id: taskId,
        title,
        totalSeconds,
        remainingSeconds: totalSeconds,
        running: true,
    };
    showTimerPanel();
    renderTimerDisplay();
    currentTask.timerId = setInterval(tick, 1000);
    saveTimerState();
}

function showTimerPanel() {
    document.getElementById("timer-panel").classList.remove("hidden");
    document.getElementById("timer-title").textContent = currentTask.title;
    document.getElementById("btn-toggle").textContent = "暂停";
}

function renderTimerDisplay() {
    const s = Math.max(0, currentTask.remainingSeconds);
    const mm = String(Math.floor(s / 60)).padStart(2, "0");
    const ss = String(s % 60).padStart(2, "0");
    document.getElementById("timer-display").textContent = `${mm}:${ss}`;
    document.title = `${mm}:${ss} · ${currentTask.title}`;
}

function tick() {
    currentTask.remainingSeconds -= 1;
    saveTimerState();
    if (currentTask.remainingSeconds <= 0) {
        clearInterval(currentTask.timerId);
        currentTask.running = false;
        onTimerFinished();
    } else {
        renderTimerDisplay();
    }
}

function toggleTimer() {
    if (!currentTask) return;
    if (currentTask.running) {
        clearInterval(currentTask.timerId);
        currentTask.running = false;
        document.getElementById("btn-toggle").textContent = "继续";
    } else {
        currentTask.timerId = setInterval(tick, 1000);
        currentTask.running = true;
        document.getElementById("btn-toggle").textContent = "暂停";
    }
    saveTimerState();
}

async function finishTimer() {
    if (!currentTask) return;
    clearInterval(currentTask.timerId);

    // 只有真正走完才加番茄（剩余 <= 0），手动完成的也记一次
    await fetch(`/api/tasks/${currentTask.id}/complete`, { method: "POST" });
    resetTimerState();
    loadTasks();
}

function cancelTimer() {
    if (!currentTask) return;
    if (!confirm("放弃本次计时？不会计入番茄数。")) return;
    clearInterval(currentTask.timerId);
    resetTimerState();
    loadTasks();
}

function resetTimerState() {
    currentTask = null;
    clearTimerState();
    document.getElementById("timer-panel").classList.add("hidden");
    document.title = "番茄钟 · 注意力管理";
}

// ========== 计时结束回调 ==========
function onTimerFinished() {
    // 第一时间清掉 localStorage，防止极端情况下刷新触发二次完成
    clearTimerState();
    playBeep();
    alert("🍅 时间到！");
    // 自动完成该任务
    fetch(`/api/tasks/${currentTask.id}/complete`, { method: "POST" })
        .finally(() => {
            resetTimerState();
            loadTasks();
        });
}

// ========== Web Audio 提示音 ==========
function playBeep() {
    try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.type = "sine";
        osc.frequency.setValueAtTime(880, ctx.currentTime);
        osc.frequency.setValueAtTime(660, ctx.currentTime + 0.12);
        gain.gain.setValueAtTime(0.3, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.3);
        osc.start();
        osc.stop(ctx.currentTime + 0.3);
    } catch (e) {
        console.warn("音频播放失败:", e);
    }
}

// ========== 工具 ==========
function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}
