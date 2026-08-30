/**
 * 收藏列表前端 — 收藏夹分类 + 排序 + 夹内搜索
 */

// 当前状态
let _currentFolderKey = "all";   // "all" | "null" | 整数folder_id
let _currentSort = "recent";
let _currentKeyword = "";

// 缓存
let _foldersData = { folders: [], uncategorized_count: 0 };
let _favItems = [];   // 当前显示的数据

document.addEventListener("DOMContentLoaded", async () => {
    // 左侧栏事件
    document.getElementById("folder-new-btn").addEventListener("click", promptCreateFolder);

    // 右侧 toolbar 事件
    document.getElementById("fav-sort").addEventListener("change", (e) => {
        _currentSort = e.target.value;
        renderFavorites();
    });
    document.getElementById("fav-keyword").addEventListener("input", (e) => {
        _currentKeyword = e.target.value.trim();
        renderFavorites();
    });

    // 初始化
    await refreshFolders();
    await loadFavorites();

    // 关闭播放器：× / 点击遮罩 / Esc
    document.getElementById("video-modal-close").addEventListener("click", closePlayer);
    document.getElementById("video-modal").addEventListener("click", (e) => {
        if (e.target.closest(".video-modal-overlay")) closePlayer();
    });
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closePlayer();
    });
});


// ===== 左侧栏：收藏夹 =====

async function refreshFolders() {
    const res = await fetch("/api/video/folders");
    _foldersData = await res.json();
    renderFolderList();
}

function renderFolderList() {
    const ul = document.getElementById("folder-list");
    ul.innerHTML = "";

    // 计算总数
    let totalCount = _foldersData.uncategorized_count;
    _foldersData.folders.forEach(f => totalCount += f.count);

    // 选项：全部
    ul.appendChild(buildFolderItem({
        key: "all", icon: "📚", name: "全部收藏", count: totalCount,
        editable: false, active: _currentFolderKey === "all",
    }));

    // 选项：未分类
    ul.appendChild(buildFolderItem({
        key: "null", icon: "📁", name: "未分类", count: _foldersData.uncategorized_count,
        editable: false, active: _currentFolderKey === "null",
    }));

    // 分隔线
    const sep = document.createElement("li");
    sep.className = "folder-sep";
    sep.textContent = "我的收藏夹";
    ul.appendChild(sep);

    // 用户收藏夹
    _foldersData.folders.forEach(f => {
        ul.appendChild(buildFolderItem({
            key: f.id, icon: "📂", name: f.name, count: f.count,
            editable: true, active: _currentFolderKey === f.id,
        }));
    });
}

function buildFolderItem(opts) {
    const li = document.createElement("li");
    li.className = "folder-item" + (opts.active ? " active" : "");
    li.dataset.key = opts.key;

    li.innerHTML = `
        <span class="folder-icon">${opts.icon}</span>
        <span class="folder-name" title="${escape(opts.name)}">${escape(opts.name)}</span>
        <span class="folder-count">${opts.count}</span>
    `;

    // 点击切换
    li.addEventListener("click", (e) => {
        if (e.target.closest(".folder-actions")) return;
        _currentFolderKey = opts.key;
        renderFolderList();
        loadFavorites();
    });

    // 可编辑：加重命名/删除
    if (opts.editable) {
        const actions = document.createElement("span");
        actions.className = "folder-actions";
        actions.innerHTML = `
            <button class="folder-btn folder-btn-edit" title="重命名">✎</button>
            <button class="folder-btn folder-btn-del" title="删除">✕</button>
        `;
        actions.querySelector(".folder-btn-edit").addEventListener("click", async (e) => {
            e.stopPropagation();
            const newName = prompt("重命名收藏夹：", opts.name);
            if (!newName || !newName.trim()) return;
            try {
                const r = await fetch(`/api/video/folders/${opts.key}`, {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ name: newName.trim() }),
                });
                if (!r.ok) { alert((await r.json()).error || "重命名失败"); return; }
                await refreshFolders();
            } catch (err) { alert("重命名失败：" + err.message); }
        });
        actions.querySelector(".folder-btn-del").addEventListener("click", async (e) => {
            e.stopPropagation();
            const confirmed = confirm(`删除收藏夹「${opts.name}」？\n里面的 ${opts.count} 个视频会自动移到「未分类」`);
            if (!confirmed) return;
            try {
                const r = await fetch(`/api/video/folders/${opts.key}`, { method: "DELETE" });
                if (!r.ok) { alert((await r.json()).error || "删除失败"); return; }
                // 如果当前查看的夹被删了，切回全部
                if (_currentFolderKey === opts.key) _currentFolderKey = "all";
                await refreshFolders();
                await loadFavorites();
            } catch (err) { alert("删除失败：" + err.message); }
        });
        li.appendChild(actions);
    }
    return li;
}

async function promptCreateFolder() {
    const name = prompt("新建收藏夹名称：");
    if (!name || !name.trim()) return;
    try {
        const r = await fetch("/api/video/folders", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: name.trim() }),
        });
        if (!r.ok) { alert((await r.json()).error || "创建失败"); return; }
        await refreshFolders();
    } catch (err) { alert("创建失败：" + err.message); }
}


// ===== 右侧：收藏列表 =====

async function loadFavorites() {
    const folder_param = _currentFolderKey === "all"
        ? ""
        : (_currentFolderKey === "null" ? "null" : String(_currentFolderKey));
    const url = "/api/video/favorites" + (folder_param ? `?folder_id=${encodeURIComponent(folder_param)}` : "");
    const res = await fetch(url);
    _favItems = await res.json();
    renderFavorites();
}

function renderFavorites() {
    const grid = document.getElementById("fav-grid");
    const empty = document.getElementById("fav-empty");
    const count = document.getElementById("fav-count");

    // 搜索过滤 + 排序
    let items = _favItems.slice();
    if (_currentKeyword) {
        const kw = _currentKeyword.toLowerCase();
        items = items.filter(v => (v.title || "").toLowerCase().includes(kw));
    }
    items = sortItems(items, _currentSort);

    count.textContent = items.length;
    grid.innerHTML = "";

    if (!items.length) {
        empty.classList.remove("hidden");
        if (_currentKeyword && _favItems.length) {
            empty.innerHTML = `没有找到包含 "${escape(_currentKeyword)}" 的视频 🔍`;
        } else {
            empty.innerHTML = `还没有收藏任何视频，去 <a href="/video">搜索页面</a> 看看吧 ✨`;
        }
        return;
    }
    empty.classList.add("hidden");
    items.forEach(v => grid.appendChild(buildCard(v)));
}

// 排序核心
function sortItems(list, key) {
    const cmpText = (a, b) => a.localeCompare(b, "zh-CN");
    switch (key) {
        case "oldest":
            return list.sort((a, b) => (a.favorited_at || "").localeCompare(b.favorited_at || ""));
        case "title-az":
            return list.sort((a, b) => cmpText(a.title || "", b.title || ""));
        case "title-za":
            return list.sort((a, b) => cmpText(b.title || "", a.title || ""));
        case "duration-short":
            return list.sort((a, b) => parseDurationToSeconds(a.duration) - parseDurationToSeconds(b.duration));
        case "duration-long":
            return list.sort((a, b) => parseDurationToSeconds(b.duration) - parseDurationToSeconds(a.duration));
        case "recent":
        default:
            return list.sort((a, b) => (b.favorited_at || "").localeCompare(a.favorited_at || ""));
    }
}

// B站 duration → 秒数（"5:30" 或 "1:23:45"）
function parseDurationToSeconds(str) {
    if (!str) return 0;
    const parts = str.split(":").map(p => parseInt(p, 10) || 0);
    if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
    if (parts.length === 2) return parts[0] * 60 + parts[1];
    return parts[0] || 0;
}

// 时间戳白名单
function safeTimestamp(raw) {
    if (!raw) return "—";
    return /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(raw) ? raw : "—";
}

// 视频卡片（包含移动到其他文件夹的下拉）
function buildCard(v) {
    const card = document.createElement("div");
    card.className = "video-card";
    const cover = v.cover_url || "";

    // 当前文件夹名
    const currentFolderName = v.folder_id
        ? (_foldersData.folders.find(f => f.id === v.folder_id)?.name || "未知")
        : "未分类";

    // 移动选项
    const moveOptions = [`<option value="">未分类</option>`]
        .concat(_foldersData.folders.map(f =>
            `<option value="${f.id}" ${f.id === v.folder_id ? "selected" : ""}>${escape(f.name)}</option>`
        )).join("");

    card.innerHTML = `
        <div class="video-thumb">
            ${cover
                ? `<img src="${escape(cover)}" alt="" onerror="this.style.display='none'">`
                : `<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;color:#9ca3af;font-size:32px;">▶</div>`
            }
            ${v.duration ? `<span class="video-duration">${escape(v.duration)}</span>` : ""}
        </div>
        <div class="video-info">
            <div class="video-title">${escape(v.title)}</div>
            <div class="video-meta">
                <div class="video-meta-left">
                    <span class="video-platform">${escape(v.platform)}</span>
                    <select class="folder-move-select" title="移动到收藏夹">
                        ${moveOptions}
                    </select>
                </div>
                <button class="fav-btn active" data-id="${escape(v.video_id)}" title="取消收藏">❤️</button>
            </div>
        </div>
    `;

    // 点击卡片 → 当前页播放（排除按钮/下拉，避免误触）
    card.addEventListener("click", (e) => {
        if (e.target.closest("button, select")) return;
        openPlayer(v);
    });

    // 取消收藏
    card.querySelector(".fav-btn").addEventListener("click", async () => {
        await fetch(`/api/video/favorites/${encodeURIComponent(v.video_id)}`, { method: "DELETE" });
        await refreshFolders();
        await loadFavorites();
    });

    // 移动收藏夹
    const moveSelect = card.querySelector(".folder-move-select");
    moveSelect.addEventListener("change", async (e) => {
        const target = e.target.value === "" ? null : parseInt(e.target.value, 10);
        try {
            const r = await fetch(`/api/video/favorites/${encodeURIComponent(v.video_id)}/move`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ folder_id: target }),
            });
            if (!r.ok) { alert((await r.json()).error || "移动失败"); e.target.value = v.folder_id || ""; return; }
            await refreshFolders();
            // 如果视频已经不在当前夹了，刷新列表
            if (_currentFolderKey !== "all") await loadFavorites();
        } catch (err) {
            alert("移动失败：" + err.message);
            e.target.value = v.folder_id || "";
        }
    });

    return card;
}

// ---- 当前页播放器（与搜索页一致）----
function buildEmbedUrl(v) {
    if (v.platform === "bilibili" && v.video_id) {
        return `https://player.bilibili.com/player.html?bvid=${encodeURIComponent(v.video_id)}&autoplay=1`;
    }
    if (v.platform === "youtube" && v.video_id) {
        return `https://www.youtube.com/embed/${encodeURIComponent(v.video_id)}?autoplay=1`;
    }
    return "";
}

function openPlayer(v) {
    const embed = buildEmbedUrl(v);
    if (!embed) {
        console.warn("[video_favorites.js] 暂无该平台的嵌入播放地址:", v);
        alert("暂不支持该视频的当前页播放");
        return;
    }
    document.getElementById("video-modal-title").textContent = v.title || "";
    document.getElementById("video-modal-iframe").src = embed;
    const modal = document.getElementById("video-modal");
    modal.classList.add("show");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    console.log("[video_favorites.js] 打开播放器:", embed);
}

function closePlayer() {
    const modal = document.getElementById("video-modal");
    if (!modal.classList.contains("show")) return;
    document.getElementById("video-modal-iframe").src = "";
    modal.classList.remove("show");
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
}

function escape(s) {
    if (!s) return "";
    const div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
}
