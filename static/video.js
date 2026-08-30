/**
 * 视频搜索前端逻辑 — 支持翻页加载更多
 */

let searchState = {
    keyword: "",
    page: 1,
    pageSize: 30,
    hasMore: false,
    loading: false,
};

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("search-form").addEventListener("submit", onSearch);
    document.getElementById("history-clear").addEventListener("click", clearSearchHistory);
    loadSearchHistory();
});

const HISTORY_KEY = "video_search_history";
const HISTORY_MAX = 10;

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
    // 去重：已存在的移到最前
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

async function onSearch(e) {
    e.preventDefault();
    const q = document.getElementById("search-input").value.trim();
    if (!q) return;

    saveSearchHistory(q);

    // 重置状态
    searchState.keyword = q;
    searchState.page = 1;
    searchState.hasMore = false;

    const btn = e.target.querySelector("button");
    btn.disabled = true;
    btn.textContent = "搜索中...";

    try {
        const data = await fetchPage();
        renderResults(data.results, true);
        updatePagination(data);
    } catch (err) {
        alert("搜索失败：" + err.message);
    } finally {
        btn.disabled = false;
        btn.textContent = "搜索";
    }
}

async function fetchPage() {
    searchState.loading = true;
    const url = `/api/video/search?q=${encodeURIComponent(searchState.keyword)}`
        + `&page=${searchState.page}&size=${searchState.pageSize}`;
    const res = await fetch(url);
    const data = await res.json();
    searchState.loading = false;
    return data;
}

function renderResults(items, replace) {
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
    // 累计数量显示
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

async function onLoadMore() {
    if (searchState.loading) return;
    searchState.page += 1;
    const btn = document.getElementById("load-more");
    if (btn) { btn.disabled = true; btn.textContent = "加载中..."; }
    try {
        const data = await fetchPage();
        renderResults(data.results, false);   // append
        updatePagination(data);
    } catch (err) {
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
        <a class="video-thumb" href="${escape(v.url)}" target="_blank" rel="noopener">
            ${cover
                ? `<img src="${escape(cover)}" alt="" onerror="this.style.display='none'">`
                : `<div style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;color:#9ca3af;font-size:32px;">▶</div>`
            }
            ${v.duration ? `<span class="video-duration">${escape(v.duration)}</span>` : ""}
        </a>
        <div class="video-info">
            <a class="video-title" href="${escape(v.url)}" target="_blank" rel="noopener">
                ${escape(v.title)}
            </a>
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

    const favBtn = card.querySelector(".fav-btn");
    favBtn.addEventListener("click", () => toggleFavorite(favBtn));
    return card;
}

async function toggleFavorite(btn) {
    const id = btn.dataset.id;
    const active = btn.classList.contains("active");
    if (!active) {
        // 先拿收藏夹列表
        let folders = [];
        try {
            const res = await fetch("/api/video/folders");
            const data = await res.json();
            folders = data.folders || [];
        } catch { /* 忽略，可能还没有收藏夹 */ }

        let folder_id = null;

        if (folders.length > 0) {
            // 弹简单选择框
            const options = ["未分类（直接收藏）"].concat(
                folders.map(f => `${f.name} (${f.count})`)
            );
            const msg = options.map((o, i) => `${i}. ${o}`).join("\n")
                + "\n\n输入数字选择收藏夹，直接回车=未分类";
            const raw = prompt(msg, "0");
            const idx = raw === null ? 0 : (parseInt(raw, 10) || 0);
            if (idx > 0 && idx <= folders.length) {
                folder_id = folders[idx - 1].id;
            }
        }

        await fetch("/api/video/favorites", {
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
        btn.classList.add("active");
        btn.textContent = "❤️";
        btn.title = "取消收藏";
    } else {
        await fetch(`/api/video/favorites/${encodeURIComponent(id)}`, { method: "DELETE" });
        btn.classList.remove("active");
        btn.textContent = "☆";
        btn.title = "收藏";
    }
}

function escape(s) {
    if (!s) return "";
    const div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
}
