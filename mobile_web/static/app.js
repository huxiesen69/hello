const MASTERED_TAB = "已熟练";
const APP_CONFIG = window.__APP_CONFIG__ || {};
const TOKEN_STORAGE_KEY = "skinReviewSyncToken";

const state = {
  snapshot: null,
  selectedTab: null,
  selectedFilter: "all",
  searchText: "",
  beforeInstallPrompt: null,
  loading: false,
  loadError: "",
  authRequired: Boolean(APP_CONFIG.auth_required),
  authError: "",
};

const summaryGrid = document.getElementById("summaryGrid");
const tabBar = document.getElementById("tabBar");
const filterChips = document.getElementById("filterChips");
const cardGrid = document.getElementById("cardGrid");
const historyList = document.getElementById("historyList");
const sectionTitle = document.getElementById("sectionTitle");
const sectionMeta = document.getElementById("sectionMeta");
const sectionStats = document.getElementById("sectionStats");
const searchInput = document.getElementById("searchInput");
const addItemButton = document.getElementById("addItemButton");
const exportButton = document.getElementById("exportButton");
const installButton = document.getElementById("installButton");
const syncBannerText = document.getElementById("syncBannerText");
const toast = document.getElementById("toast");
const errorBanner = document.getElementById("errorBanner");
const errorBannerText = document.getElementById("errorBannerText");
const retryBannerButton = document.getElementById("retryBannerButton");
const heroFocusTitle = document.getElementById("heroFocusTitle");
const heroFocusText = document.getElementById("heroFocusText");
const authPanel = document.getElementById("authPanel");
const authHelpText = document.getElementById("authHelpText");
const authForm = document.getElementById("authForm");
const authTokenInput = document.getElementById("authTokenInput");
const clearAuthButton = document.getElementById("clearAuthButton");

const itemModal = document.getElementById("itemModal");
const itemForm = document.getElementById("itemForm");
const itemIdInput = document.getElementById("itemIdInput");
const itemNameInput = document.getElementById("itemNameInput");
const itemCategoryInput = document.getElementById("itemCategoryInput");
const itemIntervalInput = document.getElementById("itemIntervalInput");
const itemNotesInput = document.getElementById("itemNotesInput");
const modalTitle = document.getElementById("modalTitle");
const deleteItemButton = document.getElementById("deleteItemButton");
const closeModalButton = document.getElementById("closeModalButton");
const cancelModalButton = document.getElementById("cancelModalButton");

const FILTERS = [
  { id: "all", label: "全部" },
  { id: "due", label: "待复习" },
  { id: "overdue", label: "已逾期" },
  { id: "upcoming", label: "7 天内到期" },
  { id: "current", label: "正常" },
];

const DEFAULT_INTERVALS = {
  高频疾病: 7,
  中频疾病: 14,
  低频疾病: 30,
  其它知识点: 30,
};

function getStoredToken() {
  return window.localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

function saveStoredToken(token) {
  const cleaned = token.trim();
  if (!cleaned) {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    return "";
  }
  window.localStorage.setItem(TOKEN_STORAGE_KEY, cleaned);
  return cleaned;
}

function readTokenFromUrl() {
  const url = new URL(window.location.href);
  const token = url.searchParams.get("token");
  if (!token) return;
  saveStoredToken(token);
  url.searchParams.delete("token");
  window.history.replaceState({}, document.title, `${url.pathname}${url.search}${url.hash}`);
}

function showToast(message) {
  if (!message) return;
  toast.textContent = message;
  toast.classList.add("toast--visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => {
    toast.classList.remove("toast--visible");
  }, 2400);
}

function setLoading(loading) {
  state.loading = loading;
  document.body.classList.toggle("is-loading", loading);
}

function renderErrorBanner() {
  const hasError = Boolean(state.loadError);
  errorBanner.hidden = !hasError;
  if (hasError) {
    errorBannerText.textContent = state.loadError;
  }
}

function renderAuthPanel() {
  const currentToken = getStoredToken();
  const shouldShow = state.authRequired && !state.snapshot && (!currentToken || Boolean(state.authError));
  authPanel.hidden = !shouldShow;
  if (!shouldShow) return;

  authTokenInput.value = currentToken;
  authHelpText.textContent =
    state.authError || "这个公网地址已开启访问保护。输入同步口令后，就能继续连接同一份复习数据。";
}

function renderLoadingState() {
  renderAuthPanel();
  summaryGrid.innerHTML = Array.from({ length: 5 })
    .map(() => `<article class="summary-card skeleton" aria-hidden="true"></article>`)
    .join("");

  tabBar.innerHTML = "";
  filterChips.innerHTML = "";
  sectionTitle.textContent = "正在整理复习面板…";
  sectionMeta.textContent = "请稍候，系统正在准备词条和同步信息。";
  sectionStats.innerHTML = `
    <span class="section-stat-pill skeleton" aria-hidden="true" style="width: 96px;"></span>
    <span class="section-stat-pill skeleton" aria-hidden="true" style="width: 84px;"></span>
  `;
  cardGrid.innerHTML = Array.from({ length: 4 })
    .map(() => `<article class="review-card skeleton" aria-hidden="true"></article>`)
    .join("");
  historyList.innerHTML = Array.from({ length: 3 })
    .map(() => `<article class="history-item skeleton" aria-hidden="true"></article>`)
    .join("");
  syncBannerText.textContent = "正在连接同步服务…";
  heroFocusTitle.textContent = "正在准备今日复习重点";
  heroFocusText.textContent = "加载完成后，这里会告诉你现在最值得先处理的内容。";
}

function renderAuthRequiredState(message) {
  renderAuthPanel();
  summaryGrid.innerHTML = `
    <article class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>先完成口令验证</h3>
      <p>${escapeHtml(message)}</p>
    </article>
  `;
  sectionTitle.textContent = "验证通过后继续";
  sectionMeta.textContent = "只要口令正确，你就可以在任何网络下继续使用这份同步数据。";
  sectionStats.innerHTML = "";
  cardGrid.innerHTML = `
    <div class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>复习数据暂未解锁</h3>
      <p>输入同步口令后，这里会自动恢复你的分类词条和进度。</p>
    </div>
  `;
  historyList.innerHTML = `
    <div class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>最近记录稍后展示</h3>
      <p>口令验证成功后，最近操作记录会和其他设备保持同步。</p>
    </div>
  `;
  syncBannerText.textContent = "当前服务已启用访问口令保护。";
  heroFocusTitle.textContent = "先完成安全验证";
  heroFocusText.textContent = "公网访问时需要先验证口令，验证通过后才会加载你的复习列表。";
}

function renderFailureState(message) {
  renderAuthPanel();
  summaryGrid.innerHTML = `
    <article class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>暂时连不上同步服务</h3>
      <p>${escapeHtml(message)}</p>
    </article>
  `;
  sectionTitle.textContent = "稍后再试也没关系";
  sectionMeta.textContent = "你可以检查网络，或者确认同步服务是否已经启动。";
  sectionStats.innerHTML = "";
  cardGrid.innerHTML = `
    <div class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>当前没有可展示的词条</h3>
      <p>重新连接成功后，这里会自动恢复你的分类复习列表。</p>
    </div>
  `;
  historyList.innerHTML = `
    <div class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>最近记录暂时不可用</h3>
      <p>等连接恢复后，你的操作历史会继续正常显示。</p>
    </div>
  `;
  syncBannerText.textContent = "当前尚未连上同步服务，请点击上方“重新加载”再试一次。";
  heroFocusTitle.textContent = "先把连接恢复好";
  heroFocusText.textContent = "同步服务恢复后，系统会继续按照既定频率提醒你复习。";
}

async function fetchJson(url, options = {}) {
  const token = getStoredToken();
  const response = await fetch(url, {
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    let message = "请求失败";
    try {
      const payload = await response.json();
      message = payload.detail || payload.message || message;
    } catch (error) {
      message = `${message}（${response.status}）`;
    }
    const requestError = new Error(message);
    if (response.status === 401) {
      requestError.code = "AUTH_REQUIRED";
    }
    throw requestError;
  }

  return response.json();
}

function parseDownloadFilename(response) {
  const disposition = response.headers.get("content-disposition") || "";
  const utfMatch = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  if (utfMatch?.[1]) {
    return decodeURIComponent(utfMatch[1]);
  }

  const plainMatch = disposition.match(/filename="?([^"]+)"?/i);
  if (plainMatch?.[1]) {
    return plainMatch[1];
  }

  return "皮肤科复习记录.xlsx";
}

async function downloadExport() {
  const token = getStoredToken();
  const response = await fetch("/api/export", {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });

  if (!response.ok) {
    let message = "导出失败";
    try {
      const payload = await response.json();
      message = payload.detail || payload.message || message;
    } catch (error) {
      message = `${message}（${response.status}）`;
    }
    const requestError = new Error(message);
    if (response.status === 401) {
      requestError.code = "AUTH_REQUIRED";
    }
    throw requestError;
  }

  const blob = await response.blob();
  const downloadUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = downloadUrl;
  link.download = parseDownloadFilename(response);
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => window.URL.revokeObjectURL(downloadUrl), 1000);
}

async function loadSnapshot({ showSkeleton = false } = {}) {
  if (showSkeleton || !state.snapshot) {
    renderLoadingState();
  }

  setLoading(true);
  state.loadError = "";
  renderErrorBanner();

  try {
    const snapshot = await fetchJson("/api/bootstrap");
    state.snapshot = snapshot;
    state.authRequired = Boolean(snapshot.access?.auth_required);
    state.authError = "";

    const tabNames = [
      ...snapshot.categories.map((category) => category.name),
      MASTERED_TAB,
    ];

    if (!state.selectedTab || !tabNames.includes(state.selectedTab)) {
      state.selectedTab = tabNames[0] || MASTERED_TAB;
    }

    renderAll();
    return snapshot;
  } catch (error) {
    if (error.code === "AUTH_REQUIRED") {
      state.authRequired = true;
      state.authError = error.message;
      state.snapshot = null;
      state.loadError = "";
      renderErrorBanner();
      renderAuthRequiredState(error.message);
    } else {
      state.loadError = error.message;
      renderErrorBanner();

      if (!state.snapshot) {
        renderFailureState(error.message);
      } else {
        showToast(`同步提醒：${error.message}`);
      }
    }
    throw error;
  } finally {
    setLoading(false);
  }
}

function renderAll() {
  if (!state.snapshot) return;
  renderAuthPanel();
  renderSummary();
  renderTabs();
  renderFilters();
  renderHeroFocus();
  renderSection();
  renderHistory();
  renderSyncBanner();
  fillCategoryOptions();
  renderErrorBanner();
}

function renderSummary() {
  const dashboard = state.snapshot.dashboard;
  const cards = [
    {
      label: "当前待复习",
      value: dashboard.due_now,
      note: dashboard.due_now ? "优先点按“已复习”清空提醒" : "今天没有待处理内容",
      tone: "due",
    },
    {
      label: "已逾期",
      value: dashboard.overdue,
      note: dashboard.overdue ? "建议先从逾期最久的内容开始" : "当前没有超时内容",
      tone: "overdue",
    },
    {
      label: "完成进度",
      value: `${dashboard.completion_rate}%`,
      note: "根据当前活跃词条自动计算",
      tone: "progress",
    },
    {
      label: "已熟练",
      value: dashboard.mastered_total,
      note: dashboard.mastered_total ? "这些词条已经移出复习轮次" : "继续累积你的熟练词条",
      tone: "mastered",
    },
    {
      label: "近 7 天记录",
      value: dashboard.completed_last_7_days,
      note: "包含复习完成与标记熟练",
      tone: "recent",
    },
  ];

  summaryGrid.innerHTML = cards
    .map(
      (card) => `
        <article class="summary-card summary-card--${card.tone}">
          <span class="summary-card__label">${card.label}</span>
          <strong>${card.value}</strong>
          <span class="summary-card__note">${card.note}</span>
        </article>
      `,
    )
    .join("");
}

function renderTabs() {
  const tabs = [
    ...state.snapshot.categories.map((category) => ({
      id: category.name,
      label: category.name,
    })),
    {
      id: MASTERED_TAB,
      label: MASTERED_TAB,
    },
  ];

  tabBar.innerHTML = tabs
    .map(
      (tab) => `
        <button class="segmented__button ${state.selectedTab === tab.id ? "is-active" : ""}" data-tab="${tab.id}">
          ${tab.label}
        </button>
      `,
    )
    .join("");
}

function renderFilters() {
  const isMastered = state.selectedTab === MASTERED_TAB;

  filterChips.innerHTML = FILTERS.filter((filter) => !isMastered || filter.id === "all")
    .map(
      (filter) => `
        <button class="chip ${state.selectedFilter === filter.id ? "is-active" : ""}" data-filter="${filter.id}">
          ${filter.label}
        </button>
      `,
    )
    .join("");
}

function renderHeroFocus() {
  const dashboard = state.snapshot.dashboard;
  const currentTab = state.selectedTab;

  if (dashboard.overdue > 0) {
    heroFocusTitle.textContent = `先处理 ${dashboard.overdue} 个已逾期词条`;
    heroFocusText.textContent =
      currentTab === MASTERED_TAB
        ? "建议先切回复习分类页，优先清掉逾期提醒，再回来整理已熟练内容。"
        : "从当前分类里最靠前的逾期词条开始，连续点按“已复习”会最省心。";
    return;
  }

  if (dashboard.due_now > 0) {
    heroFocusTitle.textContent = `今天还有 ${dashboard.due_now} 项待复习`;
    heroFocusText.textContent = "先完成这些待处理提醒，系统会自动从当前时间重新开始计时。";
    return;
  }

  if (dashboard.mastered_total > 0) {
    heroFocusTitle.textContent = "节奏稳定，继续保持";
    heroFocusText.textContent = `当前已经有 ${dashboard.mastered_total} 个词条进入“已熟练”，可以把精力留给还在轮次里的内容。`;
    return;
  }

  heroFocusTitle.textContent = "今天状态不错";
  heroFocusText.textContent = "如果想继续扩充计划，可以新增词条，或者浏览各分类的最近进度。";
}

function activeTabPayload() {
  if (!state.snapshot) return null;

  if (state.selectedTab === MASTERED_TAB) {
    return {
      type: "mastered",
      title: MASTERED_TAB,
      description: "这里保存已掌握、暂时不再进入自动复习轮次的词条。需要时可以恢复回复习队列。",
      items: state.snapshot.mastered.items,
      stats: state.snapshot.mastered.stats,
    };
  }

  const category = state.snapshot.categories.find((item) => item.name === state.selectedTab);
  if (!category) return null;

  return {
    type: "category",
    title: category.name,
    description: category.description,
    items: category.items,
    stats: category.stats,
  };
}

function filteredItems(items) {
  const keyword = state.searchText.trim().toLowerCase();

  return items.filter((item) => {
    const matchesSearch =
      !keyword ||
      item.name.toLowerCase().includes(keyword) ||
      (item.notes || "").toLowerCase().includes(keyword);

    if (!matchesSearch) return false;
    if (state.selectedTab === MASTERED_TAB) return true;
    if (state.selectedFilter === "all") return true;
    if (state.selectedFilter === "due") {
      return ["overdue", "due_today"].includes(item.status.code);
    }
    return item.status.code === state.selectedFilter;
  });
}

function renderSection() {
  const payload = activeTabPayload();
  if (!payload) return;

  const items = filteredItems(payload.items);
  sectionTitle.textContent = payload.title;
  sectionMeta.textContent = payload.description;
  sectionStats.innerHTML = renderSectionStats(payload);

  if (!items.length) {
    cardGrid.innerHTML = renderEmptyState({
      title: state.searchText ? "没有找到匹配的词条" : "当前这一栏已经很干净了",
      description: state.searchText
        ? "可以换个关键词，或者切换分类 / 状态后再看一眼。"
        : payload.type === "mastered"
          ? "之后标记为“已熟练”的词条会集中保存在这里。"
          : "没有符合当前筛选条件的内容，说明你已经把这一栏处理得不错了。",
    });
    return;
  }

  cardGrid.innerHTML = items.map((item) => renderItemCard(payload.type, item)).join("");
}

function renderSectionStats(payload) {
  if (payload.type === "mastered") {
    return `
      <span class="section-stat-pill"><strong>${payload.stats.total}</strong>已熟练</span>
      <span class="section-stat-pill"><strong>${payload.stats.last_7_days}</strong>近 7 天新增</span>
      <span class="section-stat-pill"><strong>${payload.stats.categories}</strong>涉及分类</span>
    `;
  }

  return `
    <span class="section-stat-pill"><strong>${payload.stats.total}</strong>活跃词条</span>
    <span class="section-stat-pill"><strong>${payload.stats.due_now}</strong>待复习</span>
    <span class="section-stat-pill"><strong>${payload.stats.overdue}</strong>已逾期</span>
    <span class="section-stat-pill"><strong>${payload.stats.progress_percent}%</strong>完成进度</span>
  `;
}

function renderItemCard(type, item) {
  const metaPieces = [
    `频率 ${item.interval_days} 天`,
    item.last_reviewed_at ? `最近 ${item.last_reviewed_at}` : "最近 未记录",
    item.next_due_at ? `下次 ${item.next_due_at}` : "下次 未安排",
    `累计 ${item.history_count} 次`,
  ];

  if (item.mastered_at) {
    metaPieces.push(`熟练于 ${item.mastered_at}`);
  }

  const historyPreview = (item.history_preview || [])
    .slice(0, 3)
    .map((event) => `<li>${escapeHtml(event.date)} · ${escapeHtml(event.note)}</li>`)
    .join("");

  const actionButtons =
    type === "mastered"
      ? `
        <button class="mini-button" data-action="restore" data-id="${item.id}">恢复复习</button>
        <button class="mini-button" data-action="edit" data-id="${item.id}">编辑</button>
      `
      : `
        <button class="mini-button primary" data-action="review" data-id="${item.id}">已复习</button>
        <button class="mini-button" data-action="master" data-id="${item.id}">已熟练</button>
        <button class="mini-button" data-action="edit" data-id="${item.id}">编辑</button>
      `;

  return `
    <article class="review-card status-${item.status.code}">
      <div class="review-card__top">
        <div class="review-card__title-wrap">
          <h3>${escapeHtml(item.name)}</h3>
          <span class="review-card__category">${escapeHtml(item.category)}</span>
        </div>
        <span class="status-pill">${escapeHtml(item.is_mastered ? MASTERED_TAB : item.status.label)}</span>
      </div>

      <div class="review-card__meta">
        ${metaPieces.map((piece) => `<span class="meta-chip">${escapeHtml(piece)}</span>`).join("")}
      </div>

      ${
        item.notes
          ? `<p class="review-card__notes">${escapeHtml(item.notes)}</p>`
          : ""
      }

      ${
        historyPreview
          ? `
            <div class="review-card__history">
              <span class="review-card__history-title">最近记录</span>
              <ul class="history-preview">${historyPreview}</ul>
            </div>
          `
          : ""
      }

      <div class="review-card__actions">${actionButtons}</div>
    </article>
  `;
}

function renderHistory() {
  const historyItems = state.snapshot.recent_history || [];

  if (!historyItems.length) {
    historyList.innerHTML = renderEmptyState({
      title: "还没有最近记录",
      description: "当你开始复习、标记熟练或恢复词条后，这里会自动记录下来。",
    });
    return;
  }

  historyList.innerHTML = historyItems
    .slice(0, 12)
    .map(
      (entry) => `
        <article class="history-item">
          <div class="history-item__dot" aria-hidden="true"></div>
          <div class="history-item__content">
            <div class="history-item__top">
              <strong>${escapeHtml(entry.item_name)}</strong>
              <span class="history-item__date">${escapeHtml(entry.date)}</span>
            </div>
            <p>${escapeHtml(entry.category || "未分类")}</p>
            <small>${escapeHtml(entry.note || "已记录一次操作")}</small>
          </div>
        </article>
      `,
    )
    .join("");
}

function renderSyncBanner() {
  const access = state.snapshot.access || {};
  const urls = access.lan_urls || [];

  if (urls.length) {
    const tips = escapeHtml(access.same_wifi_tip || "让手机和电脑连接同一 Wi‑Fi，然后在手机浏览器打开下面的地址即可同步使用。");
    syncBannerText.innerHTML = `
      <span>${tips}</span>
      <span class="sync-urls">${urls.map((url) => `<code>${escapeHtml(url)}</code>`).join("")}</span>
    `;
    return;
  }

  syncBannerText.textContent = access.current_url || "当前设备已经连上同步服务。";
}

function fillCategoryOptions() {
  const currentValue = itemCategoryInput.value;

  itemCategoryInput.innerHTML = state.snapshot.categories
    .map(
      (category) => `
        <option value="${category.name}">${category.name}</option>
      `,
    )
    .join("");

  if (currentValue && [...itemCategoryInput.options].some((option) => option.value === currentValue)) {
    itemCategoryInput.value = currentValue;
  }
}

function openCreateModal() {
  modalTitle.textContent = "新增词条";
  itemIdInput.value = "";
  itemNameInput.value = "";
  itemNotesInput.value = "";

  const defaultCategory = state.selectedTab === MASTERED_TAB ? "高频疾病" : state.selectedTab;
  itemCategoryInput.value = defaultCategory;
  itemIntervalInput.value = DEFAULT_INTERVALS[defaultCategory] || 30;
  deleteItemButton.hidden = true;
  itemModal.showModal();
}

function openEditModal(itemId) {
  const item = findItemById(itemId);
  if (!item) return;

  modalTitle.textContent = `编辑：${item.name}`;
  itemIdInput.value = item.id;
  itemNameInput.value = item.name;
  itemCategoryInput.value = item.category;
  itemIntervalInput.value = item.interval_days;
  itemNotesInput.value = item.notes || "";
  deleteItemButton.hidden = false;
  itemModal.showModal();
}

function closeModal() {
  if (itemModal.open) {
    itemModal.close();
  }
}

function findItemById(itemId) {
  for (const category of state.snapshot.categories) {
    const found = category.items.find((item) => item.id === itemId);
    if (found) return found;
  }

  return state.snapshot.mastered.items.find((item) => item.id === itemId) || null;
}

async function saveItem(event) {
  event.preventDefault();

  const payload = {
    name: itemNameInput.value.trim(),
    category: itemCategoryInput.value,
    interval_days: Number(itemIntervalInput.value),
    notes: itemNotesInput.value.trim(),
  };

  if (!payload.name) {
    showToast("请先填写词条名称");
    return;
  }

  const itemId = itemIdInput.value;
  const method = itemId ? "PUT" : "POST";
  const url = itemId ? `/api/items/${itemId}` : "/api/items";

  try {
    const result = await fetchJson(url, {
      method,
      body: JSON.stringify(payload),
    });
    state.snapshot = result.snapshot;
    state.loadError = "";
    closeModal();
    renderAll();
    showToast(result.message);
  } catch (error) {
    showToast(error.message);
  }
}

async function deleteCurrentItem() {
  const itemId = itemIdInput.value;
  if (!itemId) return;
  if (!window.confirm("确定删除这个词条吗？")) return;

  try {
    const result = await fetchJson(`/api/items/${itemId}`, {
      method: "DELETE",
    });
    state.snapshot = result.snapshot;
    state.loadError = "";
    closeModal();
    renderAll();
    showToast(result.message);
  } catch (error) {
    showToast(error.message);
  }
}

async function performAction(action, itemId) {
  const actionMap = {
    review: `/api/items/${itemId}/review`,
    master: `/api/items/${itemId}/master`,
    restore: `/api/items/${itemId}/restore`,
  };

  if (action === "edit") {
    openEditModal(itemId);
    return;
  }

  if (action === "master") {
    const item = findItemById(itemId);
    const okay = window.confirm(`把“${item?.name || "该词条"}”标记为已熟练吗？`);
    if (!okay) return;
  }

  try {
    const result = await fetchJson(actionMap[action], { method: "POST" });
    state.snapshot = result.snapshot;
    state.loadError = "";
    renderAll();
    showToast(result.message);
  } catch (error) {
    showToast(error.message);
  }
}

function renderEmptyState({ title, description }) {
  return `
    <div class="empty-state">
      <div class="empty-state__illustration" aria-hidden="true"></div>
      <h3>${escapeHtml(title)}</h3>
      <p>${escapeHtml(description)}</p>
    </div>
  `;
}

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function registerEvents() {
  searchInput.addEventListener("input", (event) => {
    state.searchText = event.target.value;
    renderSection();
  });

  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const token = authTokenInput.value.trim();
    if (!token) {
      showToast("请先输入同步口令");
      return;
    }

    saveStoredToken(token);
    state.authError = "";
    try {
      await loadSnapshot({ showSkeleton: true });
      showToast("口令验证成功，已连上同步服务");
    } catch (error) {
      if (error.code === "AUTH_REQUIRED") {
        showToast("口令不正确，请检查后重试");
      } else {
        showToast(error.message);
      }
    }
  });

  clearAuthButton.addEventListener("click", () => {
    saveStoredToken("");
    state.authError = "口令已清除。如需继续访问公网同步数据，请重新输入。";
    state.snapshot = null;
    renderAuthRequiredState(state.authError);
  });

  addItemButton.addEventListener("click", openCreateModal);
  exportButton.addEventListener("click", async () => {
    try {
      await downloadExport();
      showToast("导出文件已开始下载");
    } catch (error) {
      if (error.code === "AUTH_REQUIRED") {
        state.authRequired = true;
        state.authError = error.message;
        state.snapshot = null;
        renderAuthRequiredState(error.message);
      }
      showToast(error.message);
    }
  });

  installButton.addEventListener("click", async () => {
    if (!state.beforeInstallPrompt) return;
    state.beforeInstallPrompt.prompt();
    await state.beforeInstallPrompt.userChoice;
    state.beforeInstallPrompt = null;
    installButton.hidden = true;
  });

  retryBannerButton.addEventListener("click", async () => {
    try {
      await loadSnapshot({ showSkeleton: true });
      showToast("已重新连接同步服务");
    } catch (error) {
      showToast(error.message);
    }
  });

  tabBar.addEventListener("click", (event) => {
    const button = event.target.closest("[data-tab]");
    if (!button) return;
    state.selectedTab = button.dataset.tab;
    state.selectedFilter = "all";
    renderAll();
  });

  filterChips.addEventListener("click", (event) => {
    const button = event.target.closest("[data-filter]");
    if (!button) return;
    state.selectedFilter = button.dataset.filter;
    renderSection();
  });

  cardGrid.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    performAction(button.dataset.action, button.dataset.id);
  });

  itemCategoryInput.addEventListener("change", () => {
    const category = itemCategoryInput.value;
    if (!itemIdInput.value && DEFAULT_INTERVALS[category]) {
      itemIntervalInput.value = DEFAULT_INTERVALS[category];
    }
  });

  itemForm.addEventListener("submit", saveItem);
  deleteItemButton.addEventListener("click", deleteCurrentItem);
  closeModalButton.addEventListener("click", closeModal);
  cancelModalButton.addEventListener("click", closeModal);

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    state.beforeInstallPrompt = event;
    installButton.hidden = false;
  });
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker
        .register("/service-worker.js", { updateViaCache: "none" })
        .then((registration) => registration.update().catch(() => {}))
        .catch(() => {});
    });
  }
}

async function bootstrap() {
  readTokenFromUrl();
  registerEvents();
  registerServiceWorker();
  renderLoadingState();

  try {
    await loadSnapshot({ showSkeleton: true });
  } catch (error) {
    showToast(`加载失败：${error.message}`);
  }
}

bootstrap();
