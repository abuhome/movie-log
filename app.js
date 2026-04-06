const state = {
  library: null,
  search: "",
  type: "全部",
  category: "全部",
  sort: "rating"
};

const gallery = document.getElementById("gallery");
const empty = document.getElementById("empty");
const resultsMeta = document.getElementById("results-meta");
const summary = document.getElementById("summary");
const notice = document.getElementById("notice");
const footerNote = document.getElementById("footer-note");
const detail = document.getElementById("detail");
const modal = document.getElementById("modal");
const searchInput = document.getElementById("search");
const sortSelect = document.getElementById("sort");
const heroTitle = document.getElementById("hero-title");
const heroSubtitle = document.getElementById("hero-subtitle");

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatScore(item) {
  return item.ratingValue ? item.ratingValue.toFixed(1) : item.ratingText;
}

function initials(title) {
  const clean = String(title || "").trim();
  return clean.slice(0, 4) || "片单";
}

function summaryCard(label, value, note) {
  return `
    <div class="summary-card">
      <span class="summary-label">${escapeHtml(label)}</span>
      <span class="summary-value">${escapeHtml(value)}</span>
      <span class="summary-note">${escapeHtml(note)}</span>
    </div>
  `;
}

function createChips(containerId, values, selectedValue, onClick) {
  const root = document.getElementById(containerId);
  const items = ["全部"].concat(values || []);
  root.innerHTML = items.map((value) => {
    const active = value === selectedValue ? "chip active" : "chip";
    return `<button class="${active}" type="button" data-value="${escapeHtml(value)}">${escapeHtml(value)}</button>`;
  }).join("");
  root.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => onClick(button.dataset.value));
  });
}

function renderTypeChips() {
  createChips("type-chips", state.library.filters.types, state.type, (value) => {
    state.type = value;
    renderTypeChips();
    renderGallery();
  });
}

function renderCategoryChips() {
  createChips("category-chips", state.library.filters.categories, state.category, (value) => {
    state.category = value;
    renderCategoryChips();
    renderGallery();
  });
}

function itemMatches(item) {
  const keyword = state.search.trim().toLowerCase();
  const blob = [
    item.title,
    item.type,
    item.castText,
    ...(item.directors || []),
    ...(item.categories || []),
    item.intro
  ].join(" ").toLowerCase();

  const searchPass = !keyword || blob.includes(keyword);
  const typePass = state.type === "全部" || item.type === state.type;
  const categoryPass = state.category === "全部" || (item.categories || []).includes(state.category);
  return searchPass && typePass && categoryPass;
}

function sortItems(items) {
  return items.slice().sort((left, right) => {
    if (state.sort === "title") {
      return String(left.title).localeCompare(String(right.title), "zh-CN");
    }
    if (state.sort === "year") {
      return (right.year || 0) - (left.year || 0) || String(left.title).localeCompare(String(right.title), "zh-CN");
    }
    return (right.ratingValue || 0) - (left.ratingValue || 0) || (right.year || 0) - (left.year || 0);
  });
}

function cardTemplate(item) {
  const posterHtml = item.poster
    ? `<img src="${escapeHtml(item.poster)}" alt="${escapeHtml(item.title)} 海报" loading="lazy" onerror="this.style.display='none'; this.nextElementSibling.hidden=false;">`
    : "";

  const placeholderLabel = item.posterState === "pending" ? "海报待同步" : initials(item.title);
  const placeholderHidden = item.poster ? " hidden" : "";
  const tags = [item.type].concat(item.categories || []).slice(0, 5);
  const overlayText = item.posterState === "ready" ? "飞书海报已同步" : "海报附件已识别，等待下载授权";
  const intro = item.intro || "暂无介绍";

  return `
    <article class="card" data-id="${escapeHtml(item.id)}">
      <div class="poster-frame">
        ${posterHtml}
        <div class="placeholder"${placeholderHidden}><span>${escapeHtml(placeholderLabel)}</span></div>
        <div class="poster-overlay">${escapeHtml(overlayText)}</div>
      </div>
      <div class="card-body">
        <div class="eyebrow">
          <span>${escapeHtml(item.type)}</span>
          <span>${escapeHtml(item.releaseDate || "暂无时间")}</span>
        </div>
        <div class="title-line">
          <h3>${escapeHtml(item.title)}</h3>
          <div class="score">${escapeHtml(formatScore(item))}</div>
        </div>
        <div class="meta">导演：${escapeHtml((item.directors || []).join(" / ") || "暂无信息")}</div>
        <div class="meta">主演：${escapeHtml(item.castText || "暂无信息")}</div>
        <div class="tags">
          ${tags.map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`).join("")}
        </div>
        <div class="intro">${escapeHtml(intro.slice(0, 108))}${intro.length > 108 ? "..." : ""}</div>
      </div>
    </article>
  `;
}

function renderSummary() {
  const data = state.library.summary;
  const average = data.averageRating ? data.averageRating.toFixed(1) : "暂无";
  summary.innerHTML = [
    summaryCard("总条目", data.total, "飞书多维表格实时导出"),
    summaryCard("平均评分", average, "按豆瓣评分字段计算"),
    summaryCard("主力类型", data.topType, "当前片库数量最多的类型"),
    summaryCard("海报状态", `${data.postersReady}/${data.total}`, data.postersPending ? `${data.postersPending} 张待下载` : "已全部同步")
  ].join("");
}

function renderNotice() {
  const data = state.library.summary;
  const sync = state.library.sync;
  const messages = [];

  if (data.postersPending) {
    messages.push(`已识别到 ${data.postersPending} 张飞书海报附件，但当前还缺少下载授权，所以暂时显示文字占位卡片。`);
  }
  if (sync.posterErrors && sync.posterErrors.length) {
    messages.push(`有 ${sync.posterErrors.length} 张海报下载失败，补授权后重新同步即可。`);
  }

  if (messages.length) {
    notice.hidden = false;
    notice.textContent = messages.join(" ");
  } else {
    notice.hidden = true;
    notice.textContent = "";
  }
}

function renderGallery() {
  const filtered = sortItems((state.library.items || []).filter(itemMatches));
  gallery.innerHTML = filtered.map(cardTemplate).join("");
  empty.style.display = filtered.length ? "none" : "block";
  resultsMeta.textContent = `共 ${filtered.length} 部，当前排序：${state.sort === "rating" ? "评分" : state.sort === "year" ? "年份" : "片名"}`;
  gallery.querySelectorAll(".card").forEach((card) => {
    card.addEventListener("click", () => openDetail(card.dataset.id));
  });
}

function detailTemplate(item) {
  const tags = [item.type].concat(item.categories || []);
  const posterHtml = item.poster
    ? `<img src="${escapeHtml(item.poster)}" alt="${escapeHtml(item.title)} 海报">`
    : `<div class="placeholder"><span>${escapeHtml(initials(item.title))}</span></div>`;

  return `
    <div class="detail-poster">
      <div class="poster-frame">${posterHtml}</div>
    </div>
    <div class="detail-main">
      <div class="kicker">${escapeHtml(item.type)}${item.year ? ` · ${escapeHtml(item.year)}` : ""}</div>
      <h2>${escapeHtml(item.title)}</h2>
      <div class="detail-sub">评分 ${escapeHtml(formatScore(item))} · 上映时间 ${escapeHtml(item.releaseDate || "暂无信息")}</div>
      <div class="tags">
        ${tags.map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`).join("")}
      </div>
      <div class="detail-grid">
        <div class="detail-block">
          <strong>导演</strong>
          <p>${escapeHtml((item.directors || []).join(" / ") || "暂无信息")}</p>
        </div>
        <div class="detail-block">
          <strong>主演</strong>
          <p>${escapeHtml(item.castText || "暂无信息")}</p>
        </div>
        <div class="detail-block">
          <strong>介绍</strong>
          <p>${escapeHtml(item.intro || "暂无介绍")}</p>
        </div>
        <div class="detail-block">
          <strong>豆瓣热评</strong>
          <p>${escapeHtml(item.reviewFull || item.reviewExcerpt || "暂无热评")}</p>
        </div>
      </div>
    </div>
  `;
}

function openDetail(id) {
  const item = (state.library.items || []).find((entry) => entry.id === id);
  if (!item) {
    return;
  }
  detail.innerHTML = detailTemplate(item);
  modal.classList.add("open");
  document.body.style.overflow = "hidden";
}

function closeDetail() {
  modal.classList.remove("open");
  document.body.style.overflow = "";
}

async function loadLibrary() {
  const response = await fetch("./data/library.json", { cache: "no-store" });
  if (!response.ok) {
    throw new Error("读取 data/library.json 失败");
  }

  state.library = await response.json();
  heroTitle.textContent = state.library.site.title;
  heroSubtitle.textContent = state.library.site.subtitle;
  footerNote.textContent = `最近同步：${state.library.sync.generatedAt || "未知时间"} · 数据来源：飞书多维表格`;
  renderSummary();
  renderNotice();
  renderTypeChips();
  renderCategoryChips();
  renderGallery();
}

searchInput.addEventListener("input", (event) => {
  state.search = event.target.value;
  renderGallery();
});

sortSelect.addEventListener("change", (event) => {
  state.sort = event.target.value;
  renderGallery();
});

document.getElementById("modal-close").addEventListener("click", closeDetail);

modal.addEventListener("click", (event) => {
  if (event.target === modal) {
    closeDetail();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && modal.classList.contains("open")) {
    closeDetail();
  }
});

loadLibrary().catch((error) => {
  resultsMeta.textContent = "数据加载失败";
  empty.style.display = "block";
  empty.textContent = error.message;
});
