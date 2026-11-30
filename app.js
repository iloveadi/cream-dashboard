/* ==========================================================================
   크림 통합 관제 — app.js
   data.json 을 읽어 KPI · 채널 카드 · 타임라인을 그린다.
   ========================================================================== */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const OWNERS = ["전체", "크림", "콩", "웅님"];
  const PLATFORMS = ["전체", "티스토리", "블로그스팟", "워드프레스", "웹앱·SNS"];
  const STATUS_LABEL = { ok: "정상", warn: "확인 필요", error: "오류" };
  const TIMELINE_PAGE = 25;

  const state = {
    data: null,
    owner: "전체",
    platform: "전체",
    query: "",
    timelineShown: TIMELINE_PAGE,
    expanded: new Set(),
  };

  /* ------------------------------------------------------------ helpers */
  const nf = new Intl.NumberFormat("ko-KR");
  const fmtNum = (n) => (n === null || n === undefined ? "—" : nf.format(n));

  function parseISO(s) {
    if (!s) return null;
    const d = new Date(s);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function fmtDate(iso) {
    const d = parseISO(iso);
    if (!d) return "—";
    return `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  }

  function fmtFull(iso) {
    const d = parseISO(iso);
    if (!d) return "—";
    const wd = "일월화수목금토"[d.getDay()];
    return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, "0")}.${String(d.getDate()).padStart(2, "0")} (${wd}) ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  }

  /* 기준 시각은 data.json 의 수집 시각 — 기기 시계와 무관하게 일관된 상대시간 */
  function relTime(iso) {
    const d = parseISO(iso);
    const base = parseISO(state.data?.generated_at) || new Date();
    if (!d) return "";
    const diff = (base - d) / 1000;
    if (diff < -60) {
      const ahead = Math.abs(diff);
      if (ahead < 3600) return `${Math.round(ahead / 60)}분 뒤 예약`;
      if (ahead < 86400) return `${Math.round(ahead / 3600)}시간 뒤 예약`;
      return `${Math.round(ahead / 86400)}일 뒤 예약`;
    }
    if (diff < 60) return "방금 전";
    if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`;
    return `${Math.floor(diff / 86400)}일 전`;
  }

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));

  /* -------------------------------------------------------------- theme */
  const THEME_KEY = "cream-dashboard-theme";

  function applyTheme(mode) {
    document.documentElement.dataset.theme = mode;
    const btn = $("#themeBtn");
    const icon = $("#themeIcon");
    const dark = mode === "dark";
    btn.setAttribute("aria-pressed", String(dark));
    btn.setAttribute("aria-label", dark ? "라이트 모드로 전환" : "다크 모드로 전환");
    icon.textContent = dark ? "☀" : "☾";
    const meta = $('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", dark ? "#111214" : "#FAF9F6");
  }

  function initTheme() {
    let saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch { /* 사생활 보호 모드 등 */ }
    applyTheme(saved === "dark" ? "dark" : "light");
    $("#themeBtn").addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      applyTheme(next);
      try { localStorage.setItem(THEME_KEY, next); } catch { /* noop */ }
    });
  }

  /* ----------------------------------------------------------- data load */
  async function loadData() {
    const btn = $("#refreshBtn");
    btn.classList.add("is-busy");
    btn.disabled = true;
    try {
      const res = await fetch(`data.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`data.json HTTP ${res.status}`);
      const data = await res.json();
      if (!data || !Array.isArray(data.channels)) throw new Error("data.json 형식이 올바르지 않습니다.");
      state.data = data;
      renderAll();
      removeError();
      const stamp = $("#stampText");
      stamp.textContent = `최근 수집 ${data.generated_at_label} · ${data.collect_seconds}s`;
      $(".stamp")?.classList.remove("is-stale");
    } catch (err) {
      showError(err);
    } finally {
      btn.classList.remove("is-busy");
      btn.disabled = false;
    }
  }

  function showError(err) {
    let banner = $(".error-banner");
    if (!banner) {
      banner = document.createElement("div");
      banner.className = "error-banner";
      banner.setAttribute("role", "alert");
      $("main").prepend(banner);
    }
    banner.innerHTML =
      `데이터를 읽지 못했습니다 — ${esc(err.message)}<br />` +
      `이 폴더에서 <code>python3 update.py</code> 로 <code>data.json</code> 을 만든 뒤, ` +
      `<code>python3 -m http.server</code> 같은 정적 서버로 열어 주세요.`;
    const stamp = $("#stampText");
    if (stamp) stamp.textContent = "데이터 없음";
    $(".stamp")?.classList.add("is-stale");
  }

  function removeError() {
    $(".error-banner")?.remove();
  }

  /* ---------------------------------------------------------------- KPI */
  function renderKPI() {
    const s = state.data.summary;
    const blogChannels = state.data.channels.filter((c) => c.platform_group !== "웹앱·SNS").length;
    const byOwner = s.by_owner || {};
    $("#brandChannels").textContent = nf.format(s.channels);
    $("#kpiChannels").textContent = nf.format(s.channels);
    $("#kpiChannelsSub").innerHTML =
      ["크림", "콩", "웅님"].map((o) => `<strong>${o} ${byOwner[o] ?? 0}</strong>`).join(" · ") +
      `<br />블로그 ${nf.format(blogChannels)} · 웹앱·SNS ${nf.format(s.channels - blogChannels)}`;

    $("#kpiPosts").textContent = nf.format(s.total_posts_blog_tistory ?? s.total_posts);
    const p = s.total_posts_by_platform || {};
    const extra = [
      p["네이버"] ? `네이버 ${nf.format(p["네이버"])}` : null,
      p["워드프레스"] ? `워드프레스 ${nf.format(p["워드프레스"])}` : null,
    ].filter(Boolean).join(" · ");
    $("#kpiPostsSub").innerHTML =
      `티스토리 <strong>${nf.format(p["티스토리"] || 0)}</strong> · ` +
      `블로그스팟 <strong>${nf.format(p["블로그스팟"] || 0)}</strong><br />` +
      `전체 ${nf.format(s.total_posts)}편${extra ? ` (${extra})` : ""}`;

    const w = state.data.window;
    $("#kpiTodayDate").textContent = w.today.slice(5).replace("-", "/");
    $("#kpiToday").textContent = fmtNum(s.posts_today);
    $("#kpiTodaySub").innerHTML = `최근 24시간 <strong>${nf.format(s.posts_24h)}</strong>편 발행`;

    $("#kpiOk").textContent = fmtNum(s.channels_ok);
    $("#kpiOkTotal").textContent = nf.format(s.channels);
    const bits = [];
    if (s.channels_warn) bits.push(`확인 ${s.channels_warn}`);
    if (s.channels_error) bits.push(`오류 ${s.channels_error}`);
    $("#kpiOkSub").textContent = bits.length ? `${bits.join(" · ")} — 카드 상태 뱃지 참조` : "모든 채널이 정상 응답";
  }

  /* -------------------------------------------------------------- chips */
  function renderChips() {
    const chs = state.data.channels;
    const ownerHost = $("#ownerChips");
    const platHost = $("#platformChips");
    ownerHost.innerHTML = "";
    platHost.innerHTML = "";

    OWNERS.forEach((o) => {
      const n = o === "전체" ? chs.length : chs.filter((c) => c.owner === o).length;
      ownerHost.appendChild(chipEl(o, o === state.owner, `담당 ${o}`, n, () => {
        state.owner = o; state.timelineShown = TIMELINE_PAGE; renderChips(); renderCards(); renderTimeline();
      }));
    });
    PLATFORMS.forEach((p) => {
      const n = p === "전체" ? chs.length : chs.filter((c) => c.platform_group === p).length;
      platHost.appendChild(chipEl(p, p === state.platform, `플랫폼 ${p}`, n, () => {
        state.platform = p; state.timelineShown = TIMELINE_PAGE; renderChips(); renderCards(); renderTimeline();
      }));
    });
  }

  function chipEl(label, pressed, ariaLabel, count, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    b.setAttribute("aria-pressed", String(pressed));
    b.setAttribute("aria-label", `${ariaLabel} (${count}곳)`);
    b.innerHTML = `${esc(label)}<span class="count">${count}</span>`;
    b.addEventListener("click", onClick);
    return b;
  }

  /* ------------------------------------------------------------- filter */
  function matches(ch) {
    if (state.owner !== "전체" && ch.owner !== state.owner) return false;
    if (state.platform !== "전체" && ch.platform_group !== state.platform) return false;
    const q = state.query.trim().toLowerCase();
    if (!q) return true;
    const hay = [ch.name, ch.memo, ch.platform, ch.owner,
      ...(ch.posts || []).map((p) => p.title)].join(" ").toLowerCase();
    return hay.includes(q);
  }

  /* -------------------------------------------------------------- cards */
  function renderCards() {
    const host = $("#cardGrid");
    const list = state.data.channels.filter(matches);
    host.innerHTML = "";
    const frag = document.createDocumentFragment();
    list.forEach((ch) => frag.appendChild(cardEl(ch)));
    host.appendChild(frag);
    $("#emptyState").hidden = list.length > 0;
    $("#channelsMeta").textContent =
      `${list.length} / ${state.data.channels.length}곳 표시 · 카드의 「더 보기」로 최신 글 전체 확인`;
    $("#filterStatus").textContent =
      `${state.owner === "전체" ? "모든 담당" : state.owner} · ${state.platform === "전체" ? "모든 플랫폼" : state.platform}` +
      (state.query ? ` · “${state.query}” 검색` : "") + ` — ${list.length}곳`;
  }

  function cardEl(ch) {
    const article = document.createElement("article");
    article.className = `card${ch.status !== "ok" ? ` is-${ch.status}` : ""}`;
    article.id = `ch-${ch.id}`;

    const posts = ch.posts || [];
    const showAll = state.expanded.has(ch.id);
    const visible = showAll ? posts : posts.slice(0, 3);
    const hiddenCount = posts.length - visible.length;

    const note = (ch.notes && ch.notes[0]) || (ch.errors && ch.errors[0]) || "";
    const countTitle = ch.count_basis ? ` title="${esc(ch.count_basis)}"` : " title=\"글 수 미집계\"";

    article.innerHTML = `
      <div class="badges">
        <span class="badge owner" data-owner="${esc(ch.owner)}">${esc(ch.owner)}</span>
        <span class="badge plat">${esc(ch.platform)}</span>
        <span class="badge status ${esc(ch.status)}">${esc(STATUS_LABEL[ch.status] || ch.status)}</span>
      </div>
      <h3 class="card-title">
        <a href="${esc(ch.url)}" target="_blank" rel="noopener noreferrer">${esc(ch.name)}<span class="ext" aria-hidden="true">↗</span></a>
      </h3>
      <p class="card-memo">${esc(ch.memo || "")}</p>
      <dl class="stat-row">
        <div class="stat">
          <dt>총 글</dt>
          <dd${countTitle}>${ch.post_count === null ? "—" : nf.format(ch.post_count)}${ch.post_count === null ? "" : "<span class=\"rel\">편</span>"}</dd>
        </div>
        <div class="stat">
          <dt>최근 발행</dt>
          <dd class="small">${fmtDate(ch.latest_post_at)}<span class="rel">${relTime(ch.latest_post_at)}</span></dd>
        </div>
      </dl>
      <ul class="post-list">
        ${posts.length === 0
          ? `<li class="none">${
              ch.status === "warn" && ch.notes && ch.notes.some((n) => n.includes("로그인"))
                ? "로그인 벽으로 확인 제한 — 외부에서는 글 수·피드를 볼 수 없습니다"
                : (ch.platform_group === "웹앱·SNS" && ch.platform !== "네이버"
                    ? "글 피드 없음 — HTTP 응답 상태만 확인"
                    : (ch.status === "warn" ? "최근 글 피드가 없습니다 (확인 제한)" : "최근 글 피드가 없습니다"))}</li>`
          : visible.map((p) => `
            <li${showAll ? "" : ""}>
              <a href="${esc(p.link || ch.url)}" target="_blank" rel="noopener noreferrer">
                <span class="post-title">${esc(p.title)}</span>
                <span class="post-date">${fmtDate(p.published)}</span>
              </a>
            </li>`).join("")}
      </ul>
      <div class="card-foot">
        ${posts.length > 3
          ? `<button class="more-btn" type="button" aria-expanded="${showAll}">${showAll ? "접기" : `${hiddenCount}편 더 보기`}</button>`
          : `<span class="card-note">${posts.length ? `최근 ${posts.length}편 수집` : "글 수 미집계"}</span>`}
        <span class="card-note" title="${esc(note)}">${esc(ch.count_basis || "")}${ch.latency_ms ? ` · ${ch.latency_ms}ms` : ""}</span>
      </div>`;

    const more = article.querySelector(".more-btn");
    if (more) {
      more.addEventListener("click", () => {
        if (state.expanded.has(ch.id)) state.expanded.delete(ch.id);
        else state.expanded.add(ch.id);
        const fresh = cardEl(ch);
        article.replaceWith(fresh);
        fresh.querySelector(".more-btn")?.focus();
      });
    }
    return article;
  }

  /* ----------------------------------------------------------- timeline */
  function renderTimeline() {
    const host = $("#timeline");
    const ids = new Set(state.data.channels.filter(matches).map((c) => c.id));
    const q = state.query.trim().toLowerCase();
    const items = (state.data.timeline || []).filter((p) => {
      if (!ids.has(p.channel_id)) return false;
      if (!q) return true;
      return `${p.title} ${p.channel}`.toLowerCase().includes(q);
    });

    host.innerHTML = "";
    const slice = items.slice(0, state.timelineShown);
    const frag = document.createDocumentFragment();
    slice.forEach((p) => {
      const li = document.createElement("li");
      li.className = "tl-item";
      li.innerHTML = `
        <div class="tl-when">
          <span>${fmtDate(p.published)}</span>
          <span class="rel">${relTime(p.published)}</span>
        </div>
        <div class="tl-body">
          <a class="tl-title" href="${esc(p.link || "#")}" target="_blank" rel="noopener noreferrer">${esc(p.title)}</a>
          <p class="tl-meta">
            <span><span class="owner-dot" data-owner="${esc(p.owner)}"></span>${esc(p.owner)}</span>
            <span class="sep">·</span>
            <a href="#ch-${esc(p.channel_id)}" class="tl-channel">${esc(p.channel)}</a>
            <span class="sep">·</span>
            <span>${esc(p.platform)}</span>
          </p>
        </div>`;
      frag.appendChild(li);
    });
    host.appendChild(frag);

    const more = $("#timelineMore");
    const remaining = items.length - slice.length;
    more.hidden = remaining <= 0;
    if (remaining > 0) more.textContent = `더 보기 (${nf.format(remaining)}편)`;
    $("#tlMeta").textContent = items.length
      ? `${nf.format(items.length)}편 중 ${nf.format(slice.length)}편 표시 · 발행일 내림차순`
      : "조건에 맞는 최근 글이 없습니다";
  }

  /* ---------------------------------------------------------------- init */
  function renderAll() {
    renderKPI();
    renderChips();
    renderCards();
    renderTimeline();
    const notes = state.data.notes || [];
    $("#notesList").innerHTML = notes.map((n) => `<li>${esc(n)}</li>`).join("");
    $("#footerStamp").textContent =
      `마지막 수집 ${state.data.generated_at_label} · 수집 소요 ${state.data.collect_seconds}s · 채널 ${state.data.summary.channels}곳`;
  }

  function init() {
    initTheme();

    const search = $("#searchInput");
    let timer = null;
    search.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        state.query = search.value;
        state.timelineShown = TIMELINE_PAGE;
        if (state.data) { renderCards(); renderTimeline(); }
      }, 140);
    });

    $("#timelineMore").addEventListener("click", () => {
      state.timelineShown += TIMELINE_PAGE;
      renderTimeline();
    });

    $("#refreshBtn").addEventListener("click", loadData);

    loadData();

    if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
      window.addEventListener("load", () => {
        navigator.serviceWorker.register("sw.js").catch(() => { /* 오프라인 캐시는 선택 사항 */ });
      });
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
