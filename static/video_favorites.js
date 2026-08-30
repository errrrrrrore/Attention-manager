/**
 * 收藏列表前端
 */

document.addEventListener("DOMContentLoaded", loadFavorites);

async function loadFavorites() {
    const grid = document.getElementById("fav-grid");
    const empty = document.getElementById("fav-empty");
    const count = document.getElementById("fav-count");

    const res = await fetch("/api/video/favorites");
    const items = await res.json();

    count.textContent = items.length;
    grid.innerHTML = "";

    if (!items.length) {
        empty.classList.remove("hidden");
        return;
    }
    empty.classList.add("hidden");
    items.forEach(v => grid.appendChild(buildCard(v)));
}

// 时间戳白名单：只接受 "YYYY-MM-DD HH:MM:SS" 格式，异常则显示 "—"
function safeTimestamp(raw) {
    if (!raw) return "—";
    return /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(raw) ? raw : "—";
}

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
                <span class="video-platform">${escape(v.platform)} · 收藏于 ${escape(safeTimestamp(v.favorited_at))}</span>
                <button class="fav-btn active" data-id="${escape(v.video_id)}" title="取消收藏">❤️</button>
            </div>
        </div>
    `;
    const btn = card.querySelector(".fav-btn");
    btn.addEventListener("click", async () => {
        await fetch(`/api/video/favorites/${encodeURIComponent(v.video_id)}`, { method: "DELETE" });
        card.remove();
        const remaining = document.querySelectorAll(".video-card").length;
        document.getElementById("fav-count").textContent = remaining;
        if (remaining === 0) {
            document.getElementById("fav-empty").classList.remove("hidden");
        }
    });
    return card;
}

function escape(s) {
    if (!s) return "";
    const div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
}
