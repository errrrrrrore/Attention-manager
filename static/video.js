/**
 * 视频搜索前端逻辑 — 支持 URL 参数持久化 + 翻页 + 事件委托收藏
 */

let searchState = {
    keyword: "",
    page: 1,
    pageSize: 30,
    hasMore: false,
    loading: false,
};

const HISTORY_KEY = "video_search_history";
const HISTORY_MAX = 10;

document.addEventListener("DOMContentLoaded", () => {
    console.log("[video.js] DOMContentLoaded, 初始化...");

    document.getElementById("search-form").addEventListener("submit", onSearch);
    document.getElementById("history-clear").addEventListener("click", clearSearchHistory);

    // 事件委托：收藏按钮 → 收藏；卡片其他区域 → 当前页播放
    document.getElementById("results-grid").addEventListener("click", (e) => {
        const btn = e.target.closest(".fav-btn");
        if (btn) {
            console.log("[video.js] 事件委托捕获收藏按钮点击", btn.dataset.id);
            toggleFavorite(btn);
            return;
        }
        const card = e.target.closest(".video-card");
        if (card && card._video) {
            console.log("[video.js] 点击卡片，打开当前页播放", card._video.video_id);
            openPlayer(card._video);
        }
    });

    // 关闭播放器：× 按钮 / 点击遮罩 / Esc
    document.getElementById("video-modal-close").addEventListener("click", closePlayer);
    document.getElementById("video-modal").addEventListener("click", (e) => {
        if (e.target.closest(".video-modal-overlay")) closePlayer();
    });
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closePlayer();
    });

    loadSearchHistory();

    // 从 URL 恢复状态
    const params = new URLSearchParams(location.search);
    const q = (params.get("q") || "").trim();
    const page = parseInt(params.get("page"), 10) || 1;
    if (q) {
        console.log("[video.js] 从 URL 恢复搜索: q=", q, "page=", page);
        document.getElementById("search-input").value = q;
        searchState.keyword = q;
        searchState.page = page;
        autoFetchAndRender();
    }
});

// ---- URL 同步 ----
function syncUrl() {
    const params = new URLSearchParams();
    params.set("q", searchState.keyword);
    if (searchState.page > 1) params.set("page", String(searchState.page));
    const newUrl = location.pathname + "?" + params.toString();
    history.replaceState(null, "", newUrl);
    console.log("[video.js] URL 同步:", newUrl);
}

// ---- 自动恢复搜索 ----
async function autoFetchAndRender() {
    try {
        const data = await fetchPage();
        renderResults(data.results, true);
        updatePagination(data);
    } catch (err) {
        console.error("[video.js] 自动恢复搜索失败:", err);
    }
}

// ---- 搜索历史（localStorage）----
function loadSearchHistory() {
    let list = [];
    try { list = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]"); } catch { list = []; }
    const container = document.getElementById("search-history");
    const tags = document.getElementById("history-tags");
    tags.innerHTML = "";
    if (!list.length) { container.classList.add("hidden"); return; }
    container.classList.remove("hidden");
    list.forEach(q => {
        const span = document.createElement("span");
        span.className = "history-tag";
        span.textContent = q;
        span.addEventListener("click", () => {
            document.getElementById("search-input").value = q;
            document.getElementById("search-form").dispatchEvent(new Event("submit"));
        });
        tags.appendChild(span);
    });
}

function saveSearchHistory(q) {
    let list = [];
    try { list = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]"); } catch { list = []; }
    list = list.filter(x => x !== q);
    list.unshift(q);
    if (list.length > HISTORY_MAX) list = list.slice(0, HISTORY_MAX);
    localStorage.setItem(HISTORY_KEY, JSON.stringify(list));
    loadSearchHistory();
}

function clearSearchHistory() {
    localStorage.removeItem(HISTORY_KEY);
    loadSearchHistory();
}

// ---- 搜索提交 ----
async function onSearch(e) {
    e.preventDefault();
    const q = document.getElementById("search-input").value.trim();
    if (!q) return;

    console.log("[video.js] onSearch, q=", q);
    saveSearchHistory(q);

    searchState.keyword = q;
    searchState.page = 1;
    searchState.hasMore = false;
    syncUrl();

    const btn = e.target.querySelector("button");
    btn.disabled = true;
    btn.textContent = "搜索中...";

    try {
        const data = await fetchPage();
        renderResults(data.results, true);
        updatePagination(data);
    } catch (err) {
        console.error("[video.js] 搜索失败:", err);
        alert("搜索失败：" + err.message);
    } finally {
        btn.disabled = false;
        btn.textContent = "搜索";
    }
}

// ---- 网络请求 ----
async function fetchPage() {
    searchState.loading = true;
    const url = `/api/video/search?q=${encodeURIComponent(searchState.keyword)}`
        + `&page=${searchState.page}&size=${searchState.pageSize}`;
    console.log("[video.js] fetchPage:", url);
    const res = await fetch(url);
    if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
    }
    const data = await res.json();
    searchState.loading = false;
    return data;
}

// ---- 渲染结果 ----
function renderResults(items, replace) {
    console.log("[video.js] renderResults, items=", items.length, "replace=", replace);
    const grid = document.getElementById("results-grid");
    const header = document.getElementById("results-header");
    const empty = document.getElementById("empty-state");

    if (replace) grid.innerHTML = "";

    if (replace && !items.length) {
        header.classList.add("hidden");
        empty.classList.remove("hidden");
        empty.textContent = "没有找到相关视频 😢";
        return;
    }

    header.classList.remove("hidden");
    const existing = replace ? 0 : document.querySelectorAll("#results-grid .video-card").length;
    document.getElementById("results-count").textContent = existing + items.length;
    empty.classList.add("hidden");

    items.forEach(v => grid.appendChild(buildCard(v)));
}

function updatePagination(data) {
    searchState.hasMore = !!data.has_more;

    let loadMore = document.getElementById("load-more");
    if (searchState.hasMore) {
        if (!loadMore) {
            loadMore = document.createElement("button");
            loadMore.id = "load-more";
            loadMore.className = "btn btn-ghost load-more-btn";
            loadMore.textContent = "加载更多 ▼";
            loadMore.addEventListener("click", onLoadMore);
            document.querySelector(".results-section").appendChild(loadMore);
        }
        loadMore.style.display = "";
    } else if (loadMore) {
        loadMore.style.display = "none";
    }
}

// ---- 翻页加载 ----
async function onLoadMore() {
    if (searchState.loading) return;
    searchState.page += 1;
    syncUrl();
    const btn = document.getElementById("load-more");
    if (btn) { btn.disabled = true; btn.textContent = "加载中..."; }
    try {
        const data = await fetchPage();
        renderResults(data.results, false);
        updatePagination(data);
    } catch (err) {
        console.error("[video.js] 加载失败:", err);
        alert("加载失败：" + err.message);
        searchState.page -= 1;
    } finally {
        if (btn) { btn.disabled = false; btn.textContent = "加载更多 ▼"; }
    }
}

// ---- 卡片构建 ----
function buildCard(v) {
    const card = document.createElement("div");
    card.className = "video-card";
    const cover = v.cover_url || "";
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
                <span class="video-platform">${escape(v.platform)}</span>
                <button class="fav-btn ${v.favorited ? "active" : ""}"
                        data-id="${escape(v.video_id)}"
                        data-title="${escape(v.title)}"
                        data-cover="${escape(v.cover_url || "")}"
                        data-duration="${escape(v.duration || "")}"
                        data-platform="${escape(v.platform)}"
                        data-url="${escape(v.url)}"
                        title="${v.favorited ? "取消收藏" : "收藏"}">
                    ${v.favorited ? "❤️" : "☆"}
                </button>
            </div>
        </div>
    `;
    // 仅供事件委托里的卡片点击读取原始数据
    card._video = v;
    // 事件委托已在 #results-grid 层面统一处理，这里不需要单独绑定
    return card;
}

// ---- 当前页播放器 ----
// 构造嵌入播放器地址：video_id 即 BVID
function buildEmbedUrl(v) {
    if (v.platform === "bilibili" && v.video_id) {
        return `https://player.bilibili.com/player.html?bvid=${encodeURIComponent(v.video_id)}&autoplay=1`;
    }
    // 预留：YouTube 数据接入后可启用
    if (v.platform === "youtube" && v.video_id) {
        return `https://www.youtube.com/embed/${encodeURIComponent(v.video_id)}?autoplay=1`;
    }
    return "";
}

function openPlayer(v) {
    const embed = buildEmbedUrl(v);
    if (!embed) {
        console.warn("[video.js] 暂无该平台的嵌入播放地址:", v);
        alert("暂不支持该视频的当前页播放");
        return;
    }
    document.getElementById("video-modal-title").textContent = v.title || "";
    document.getElementById("video-modal-iframe").src = embed;
    const modal = document.getElementById("video-modal");
    modal.classList.add("show");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden"; // 锁定背景滚动
    console.log("[video.js] 打开播放器:", embed);
}

function closePlayer() {
    const modal = document.getElementById("video-modal");
    if (!modal.classList.contains("show")) return;
    // 清空 iframe src，停止播放并释放资源
    document.getElementById("video-modal-iframe").src = "";
    modal.classList.remove("show");
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
}

// ---- 收藏/取消收藏 ----
async function toggleFavorite(btn) {
    const id = btn.dataset.id;
    const active = btn.classList.contains("active");
    console.log("[video.js] toggleFavorite, id=", id, "当前状态 active=", active);

    try {
        if (!active) {
            // 收藏 → 弹出收藏夹选择
            let folders = [];
            try {
                const res = await fetch("/api/video/folders");
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                const data = await res.json();
                folders = data.folders || [];
            } catch (e) {
                console.warn("[video.js] 获取收藏夹失败（可能还没有收藏夹）:", e);
            }

            let folder_id = null;

            if (folders.length > 0) {
                const options = ["未分类（直接收藏）"].concat(
                    folders.map(f => `${f.name} (${f.count})`)
                );
                const msg = options.map((o, i) => `${i}. ${o}`).join("\n")
                    + "\n\n输入数字选择收藏夹，直接回车=未分类";
                const raw = prompt(msg, "0");
                if (raw === null) {
                    console.log("[video.js] 用户取消了收藏夹选择，跳过收藏");
                    return;
                }
                const idx = parseInt(raw, 10) || 0;
                if (idx > 0 && idx <= folders.length) {
                    folder_id = folders[idx - 1].id;
                    console.log("[video.js] 选择收藏夹:", folder_id);
                }
            }

            const res = await fetch("/api/video/favorites", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    video_id: id,
                    title: btn.dataset.title,
                    cover_url: btn.dataset.cover,
                    duration: btn.dataset.duration,
                    platform: btn.dataset.platform,
                    url: btn.dataset.url,
                    folder_id: folder_id,
                }),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.error || `HTTP ${res.status}`);
            }
            const data = await res.json();
            console.log("[video.js] 收藏成功:", data);

            // 确认成功后才更新按钮状态
            btn.classList.add("active");
            btn.textContent = "❤️";
            btn.title = "取消收藏";
        } else {
            // 取消收藏
            const res = await fetch(`/api/video/favorites/${encodeURIComponent(id)}`, { method: "DELETE" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            console.log("[video.js] 取消收藏成功:", id);

            btn.classList.remove("active");
            btn.textContent = "☆";
            btn.title = "收藏";
        }
    } catch (err) {
        console.error("[video.js] toggleFavorite 失败:", err);
        alert("操作失败：" + err.message);
    }
}

// ---- 工具 ----
function escape(s) {
    if (!s) return "";
    const div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
}
