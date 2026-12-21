import "./style.css";

import Alpine from "alpinejs";
import htmx from "htmx.org";

window.htmx = htmx;
window.Alpine = Alpine;

Alpine.store("live", { paused: false });

Alpine.data("appNav", () => ({
  activePanel: "",
  tabletPanel: "",
  sheetOpen: false,
  mobileMenuOpen: false,
  profileOpen: false,
  _hoverOpenTimer: null,
  _hoverCloseTimer: null,
  _lastFocus: null,
  _sheetPushed: false,
  _keyHandler: null,
  _docClickHandler: null,
  _popStateHandler: null,

  init() {
    this._keyHandler = (event) => {
      if (event.key === "Escape") {
        if (this.mobileMenuOpen) {
          event.preventDefault();
          this.mobileMenuOpen = false;
          return;
        }
        if (this.sheetOpen) {
          event.preventDefault();
          this.closeSheet();
          return;
        }
        if (this.activePanel) {
          event.preventDefault();
          this.closeAll(true);
          return;
        }
        if (this.tabletPanel) {
          event.preventDefault();
          this.closeTabletPanel(true);
          return;
        }
        if (this.profileOpen) {
          this.profileOpen = false;
        }
      }
      if (event.key === "Tab" && this.sheetOpen) {
        this.trapSheetFocus(event);
      }
    };
    this._docClickHandler = (event) => {
      if (this.mobileMenuOpen && !event.target.closest("header")) {
        this.mobileMenuOpen = false;
      }
      if (!this.$root.contains(event.target)) {
        this.profileOpen = false;
        if (!this.sheetOpen && this.activePanel) {
          this.closeAll();
        }
      }
    };
    this._popStateHandler = () => {
      if (this.sheetOpen) {
        this.closeSheet(true);
      }
    };
    window.addEventListener("keydown", this._keyHandler);
    document.addEventListener("click", this._docClickHandler);
    window.addEventListener("popstate", this._popStateHandler);

    this.$nextTick(() => {
      const params = new URLSearchParams(window.location.search);
      const slug = params.get("rubrik");
      if (!slug || !window.matchMedia("(max-width: 1023px)").matches) {
        return;
      }
      const target = document.getElementById(`mobile-rubric-${slug}`);
      if (!target) {
        return;
      }
      this.mobileMenuOpen = true;
      this.$nextTick(() => target.scrollIntoView({ behavior: "auto", block: "start" }));
    });
  },

  destroy() {
    if (this._keyHandler) {
      window.removeEventListener("keydown", this._keyHandler);
    }
    if (this._docClickHandler) {
      document.removeEventListener("click", this._docClickHandler);
    }
    if (this._popStateHandler) {
      window.removeEventListener("popstate", this._popStateHandler);
    }
    this.clearHoverTimers();
    document.body.classList.remove("nav-sheet-open");
  },

  clearHoverTimers() {
    if (this._hoverOpenTimer) {
      window.clearTimeout(this._hoverOpenTimer);
      this._hoverOpenTimer = null;
    }
    if (this._hoverCloseTimer) {
      window.clearTimeout(this._hoverCloseTimer);
      this._hoverCloseTimer = null;
    }
  },

  openPanel(slug) {
    this.clearHoverTimers();
    this.profileOpen = false;
    this.activePanel = slug;
  },

  openOnHover(slug) {
    this.cancelClose();
    if (this._hoverOpenTimer) {
      window.clearTimeout(this._hoverOpenTimer);
    }
    this._hoverOpenTimer = window.setTimeout(() => {
      this._hoverOpenTimer = null;
      this.activePanel = slug;
    }, 140);
  },

  scheduleClose() {
    if (this._hoverOpenTimer) {
      window.clearTimeout(this._hoverOpenTimer);
      this._hoverOpenTimer = null;
    }
    if (this._hoverCloseTimer) {
      window.clearTimeout(this._hoverCloseTimer);
    }
    this._hoverCloseTimer = window.setTimeout(() => {
      this._hoverCloseTimer = null;
      this.activePanel = "";
    }, 220);
  },

  cancelClose() {
    if (this._hoverCloseTimer) {
      window.clearTimeout(this._hoverCloseTimer);
      this._hoverCloseTimer = null;
    }
  },

  togglePanel(slug) {
    this.clearHoverTimers();
    this.profileOpen = false;
    this.activePanel = this.activePanel === slug ? "" : slug;
  },

  closeAll(returnFocus = false) {
    const slug = this.activePanel;
    this.clearHoverTimers();
    this.activePanel = "";
    if (returnFocus && slug) {
      this.$nextTick(() => {
        this.$root.querySelector(`[aria-controls="mega-panel-${slug}"]`)?.focus();
      });
    }
  },

  openTabletPanel(slug) {
    this.tabletPanel = slug;
    this.$nextTick(() => {
      document
        .querySelector(`#tablet-flyout-${slug} a, #tablet-flyout-${slug} button`)
        ?.focus({ preventScroll: true });
    });
  },

  toggleTabletPanel(slug) {
    if (this.tabletPanel === slug) {
      this.closeTabletPanel();
      return;
    }
    this.openTabletPanel(slug);
  },

  closeTabletPanel(returnFocus = false) {
    const slug = this.tabletPanel;
    this.tabletPanel = "";
    if (returnFocus && slug) {
      this.$nextTick(() => {
        this.$root.querySelector(`[aria-controls="tablet-flyout-${slug}"]`)?.focus();
      });
    }
  },

  openSheet(slug = "", options = {}) {
    if (this.sheetOpen) {
      if (slug) {
        this.scrollSheetTo(slug);
      }
      return;
    }
    this._lastFocus = document.activeElement;
    this.sheetOpen = true;
    document.body.classList.add("nav-sheet-open");
    if (!options.fromHistory) {
      try {
        window.history.pushState({ czSheet: true }, "", window.location.href);
        this._sheetPushed = true;
      } catch (error) {
        this._sheetPushed = false;
      }
    }
    this.$nextTick(() => {
      this.$refs.sheetPanel?.focus({ preventScroll: true });
      if (slug) {
        this.scrollSheetTo(slug, "auto");
      }
    });
  },

  closeSheet(fromHistory = false) {
    if (!this.sheetOpen) {
      return;
    }
    this.sheetOpen = false;
    document.body.classList.remove("nav-sheet-open");
    if (!fromHistory && this._sheetPushed) {
      this._sheetPushed = false;
      window.history.back();
    } else {
      this._sheetPushed = false;
    }
    this.$nextTick(() => {
      if (this._lastFocus && typeof this._lastFocus.focus === "function") {
        this._lastFocus.focus({ preventScroll: true });
      }
    });
  },

  scrollSheetTo(slug, behavior = "smooth") {
    const target = this.$root.querySelector(`[data-sheet-rubric="${slug}"]`);
    if (target) {
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      target.scrollIntoView({
        behavior: reduced ? "auto" : behavior,
        block: "start",
      });
    }
  },

  openSearchFromSheet() {
    this.closeSheet();
    window.dispatchEvent(new CustomEvent("cz:open-search"));
  },

  trapSheetFocus(event) {
    const panel = this.$refs.sheetPanel;
    if (!panel) {
      return;
    }
    const focusables = Array.from(
      panel.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      ),
    ).filter((element) => element.offsetParent !== null);
    if (!focusables.length) {
      event.preventDefault();
      return;
    }
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === panel)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  },
}));

Alpine.data("landingStory", () => ({
  rootEl: null,
  enhanced: false,
  started: false,
  playing: false,
  paused: false,
  finished: false,
  observer: null,
  visibilityHandler: null,
  finishTimer: null,
  remainingMs: 13500,
  timerStartedAt: 0,

  init() {
    this.rootEl = this.$el;
    const reduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      this.started = true;
      this.finished = true;
      return;
    }
    this.enhanced = true;
    this.visibilityHandler = () => {
      if (document.hidden) {
        if (this.playing) {
          this.pause();
        }
      } else if (this.started && !this.finished && this.paused) {
        this.resume();
      }
    };
    document.addEventListener("visibilitychange", this.visibilityHandler);
    if (typeof IntersectionObserver === "function") {
      this.observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              if (!this.started && entry.intersectionRatio >= 0.25) {
                this.start();
              } else if (this.started && this.paused) {
                this.resume();
              }
            } else if (this.playing) {
              this.pause();
            }
          });
        },
        { threshold: [0, 0.3] },
      );
      this.observer.observe(this.rootEl);
    } else {
      this.start();
    }
  },

  destroy() {
    if (this.finishTimer) {
      window.clearTimeout(this.finishTimer);
      this.finishTimer = null;
    }
    if (this.observer) {
      this.observer.disconnect();
      this.observer = null;
    }
    if (this.visibilityHandler) {
      document.removeEventListener("visibilitychange", this.visibilityHandler);
    }
  },

  start() {
    this.started = true;
    this.remainingMs = 13500;
    this.beginPlayback();
  },

  beginPlayback() {
    if (this.finishTimer) {
      window.clearTimeout(this.finishTimer);
      this.finishTimer = null;
    }
    this.enhanced = true;
    this.finished = false;
    this.paused = false;
    this.playing = false;
    this.rootEl.classList.add("is-resetting");
    void this.rootEl.offsetWidth;
    this.$nextTick(() => {
      this.playing = true;
      this.beginTimer();
      this.rootEl.classList.remove("is-resetting");
    });
  },

  beginTimer() {
    if (this.finishTimer) {
      window.clearTimeout(this.finishTimer);
    }
    this.timerStartedAt = Date.now();
    this.finishTimer = window.setTimeout(() => this.complete(), this.remainingMs);
  },

  complete() {
    this.finishTimer = null;
    this.playing = false;
    this.finished = true;
    this.paused = false;
  },

  replay() {
    this.started = true;
    this.remainingMs = 13500;
    this.beginPlayback();
  },

  pause() {
    if (this.finishTimer) {
      window.clearTimeout(this.finishTimer);
      this.finishTimer = null;
      const elapsed = Date.now() - this.timerStartedAt;
      this.remainingMs = Math.max(0, this.remainingMs - elapsed);
    }
    this.paused = true;
  },

  resume() {
    this.paused = false;
    if (this.remainingMs > 0) {
      this.beginTimer();
    } else {
      this.complete();
    }
  },
}));

Alpine.data("challengeTimer", (startedAt, durationMinutes) => ({
  remaining: "–",
  finished: false,
  intervalId: null,
  init() {
    const end = new Date(startedAt).getTime() + durationMinutes * 60000;
    const tick = () => {
      const diff = end - Date.now();
      this.finished = diff <= 0;
      const remaining = Math.max(0, diff);
      const minutes = Math.floor(remaining / 60000);
      const seconds = Math.floor((remaining % 60000) / 1000);
      this.remaining = `${minutes}:${String(seconds).padStart(2, "0")}`;
    };
    tick();
    this.intervalId = setInterval(tick, 1000);
  },
  destroy() {
    if (this.intervalId) {
      clearInterval(this.intervalId);
    }
  },
}));

Alpine.data("surpriseDoor", () => ({
  opening: false,
  error: "",
  timer: null,

  handleClick(event) {
    if (this.opening) {
      event.preventDefault();
      return;
    }
    const reducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) {
      return;
    }
    event.preventDefault();
    this.opening = true;
    this.error = "";
    const form = event.currentTarget.form;
    this.timer = window.setTimeout(() => {
      this.timer = null;
      if (!form) {
        this.opening = false;
        return;
      }
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit();
      } else {
        form.submit();
      }
    }, 760);
  },

  handleAfterRequest(event) {
    if (event.detail && event.detail.successful === false) {
      this.reset();
      this.error = "Das Türchen konnte nicht geöffnet werden. Bitte versuche es erneut.";
    }
  },

  reset() {
    if (this.timer) {
      window.clearTimeout(this.timer);
      this.timer = null;
    }
    this.opening = false;
  },

  destroy() {
    if (this.timer) {
      window.clearTimeout(this.timer);
    }
  },
}));

Alpine.data("appSearch", (endpoint) => ({
  open: false,
  query: "",
  results: "",
  loading: false,
  error: false,
  activeIndex: -1,
  timer: null,
  controller: null,
  savedScroll: 0,
  shortcutHandler: null,
  escapeHandler: null,
  openRequestHandler: null,
  init() {
    this.shortcutHandler = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        this.openSearch();
      }
    };
    this.escapeHandler = (event) => {
      if (event.key === "Escape" && this.open) {
        event.preventDefault();
        event.stopImmediatePropagation();
        this.close();
      }
    };
    this.openRequestHandler = () => this.openSearch();
    window.addEventListener("keydown", this.shortcutHandler);
    window.addEventListener("keydown", this.escapeHandler, true);
    window.addEventListener("cz:open-search", this.openRequestHandler);
    this.$watch("query", () => this.scheduleSearch());
  },

  destroy() {
    if (this.shortcutHandler) {
      window.removeEventListener("keydown", this.shortcutHandler);
    }
    if (this.escapeHandler) {
      window.removeEventListener("keydown", this.escapeHandler, true);
    }
    if (this.openRequestHandler) {
      window.removeEventListener("cz:open-search", this.openRequestHandler);
    }
    this.cancelSearch();
  },

  openSearch() {
    if (this.open) {
      this.$refs.searchInput?.focus({ preventScroll: true });
      return;
    }
    this.savedScroll = window.scrollY;
    this.open = true;
    this.error = false;
    this.$nextTick(() => {
      this.$refs.searchInput?.focus({ preventScroll: true });
      this.restoreScroll();
      this.runSearch();
    });
  },

  close() {
    this.cancelSearch();
    this.open = false;
    this.$nextTick(() => {
      this.$refs.searchButton?.focus({ preventScroll: true });
      this.restoreScroll();
    });
  },

  cancelSearch() {
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    if (this.controller) {
      this.controller.abort();
      this.controller = null;
    }
    this.loading = false;
  },

  scheduleSearch() {
    if (!this.open) {
      return;
    }
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    if (this.controller) {
      this.controller.abort();
      this.controller = null;
    }
    const term = this.query.trim();
    if (!term) {
      this.runSearch();
      return;
    }
    if (term.length < 2) {
      this.results = "";
      this.loading = false;
      this.error = false;
      this.activeIndex = -1;
      return;
    }
    this.loading = true;
    this.error = false;
    this.timer = setTimeout(() => {
      this.timer = null;
      this.runSearch();
    }, 800);
  },

  async runSearch() {
    if (!this.open) {
      return;
    }
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    if (this.controller) {
      this.controller.abort();
    }
    const controller = new AbortController();
    this.controller = controller;
    this.loading = true;
    this.error = false;
    try {
      const response = await fetch(`${endpoint}?q=${encodeURIComponent(this.query.trim())}`, {
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" },
        signal: controller.signal,
      });
      if (!response.ok) {
        throw new Error("search failed");
      }
      const html = await response.text();
      if (this.controller !== controller) {
        return;
      }
      this.results = html;
      this.activeIndex = 0;
      this.$nextTick(() => {
        this.syncActive();
        if (this.$refs.results) {
          this.$refs.results.scrollTop = 0;
        }
        this.restoreScroll();
      });
    } catch (error) {
      if (error.name !== "AbortError" && this.controller === controller) {
        this.error = true;
        this.results = "";
        this.activeIndex = -1;
      }
    } finally {
      if (this.controller === controller) {
        this.loading = false;
      }
    }
  },

  resultLinks() {
    return Array.from(this.$refs.results?.querySelectorAll("a[data-search-result]") || []);
  },

  syncActive() {
    const links = this.resultLinks();
    links.forEach((link, index) => {
      const active = index === this.activeIndex;
      link.classList.toggle("is-active", active);
      link.setAttribute("aria-selected", active ? "true" : "false");
    });
    const active = links[this.activeIndex];
    const input = this.$refs.searchInput;
    if (active && input) {
      input.setAttribute("aria-activedescendant", active.id);
    } else if (input) {
      input.removeAttribute("aria-activedescendant");
    }
  },

  move(delta) {
    const links = this.resultLinks();
    if (!links.length) {
      return;
    }
    if (this.activeIndex < 0) {
      this.activeIndex = delta > 0 ? 0 : links.length - 1;
    } else {
      this.activeIndex = (this.activeIndex + delta + links.length) % links.length;
    }
    this.syncActive();
  },

  chooseActive() {
    const links = this.resultLinks();
    if (!links.length) {
      return;
    }
    const link = links[this.activeIndex] || links[0];
    if (link) {
      window.location.assign(link.href);
    }
  },

  restoreScroll() {
    if (window.scrollY !== this.savedScroll) {
      const root = document.documentElement;
      const behavior = root.style.scrollBehavior;
      root.style.scrollBehavior = "auto";
      window.scrollTo(0, this.savedScroll);
      root.style.scrollBehavior = behavior;
    }
  },
}));

Object.defineProperty(window, "czLivePaused", {
  get() {
    const store = Alpine.store("live");
    return (
      document.hidden ||
      document.body.dataset.shieldActive === "1" ||
      Boolean(store && store.paused)
    );
  },
});

window.czAckNotice = function (id) {
  const url = document.body.dataset.noticeSeenUrl;
  if (!url || !id) return Promise.resolve();
  const token = document.querySelector('meta[name="csrf-token"]');
  const body = new URLSearchParams({ id: String(id) });
  return fetch(url, {
    method: "POST",
    credentials: "same-origin",
    keepalive: true,
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      "X-CSRFToken": token ? token.content : "",
    },
    body: body.toString(),
  }).catch(() => {});
};

function syncAppBadge() {
  const element = document.getElementById("app-unread-count");
  if (!element || !("setAppBadge" in navigator)) return;
  const unread = Number(element.dataset.count || "0");
  if (unread > 0) {
    navigator.setAppBadge(unread).catch(() => {});
  } else {
    navigator.clearAppBadge().catch(() => {});
  }
}

document.addEventListener("htmx:afterSwap", (event) => {
  const target = event.detail.target;
  if (!target) return;
  const liveRegion =
    target.closest?.("[data-live]") || (target.matches?.("[data-live]") ? target : null);
  if (liveRegion) {
    liveRegion.classList.add("live-updated");
    setTimeout(() => liveRegion.classList.remove("live-updated"), 2000);
  }
  if (target.id === "chat-thread" && target.dataset.nearBottom !== "0") {
    target.scrollTop = target.scrollHeight;
  }
syncAppBadge();

(function () {
  const KEY = "czScrollRestore";
  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement) || form.hasAttribute("hx-post")) return;
      sessionStorage.setItem(
        KEY,
        JSON.stringify({ path: window.location.pathname, y: window.scrollY })
      );
    },
    true
  );
  window.addEventListener("load", () => {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return;
    sessionStorage.removeItem(KEY);
    try {
      const data = JSON.parse(raw);
      if (data.path === window.location.pathname && Number.isFinite(data.y)) {
        window.scrollTo({ top: data.y, behavior: "instant" });
      }
    } catch (error) {
      sessionStorage.removeItem(KEY);
    }
  });
})();
});

document.addEventListener(
  "scroll",
  (event) => {
    const element = event.target;
    if (element && element.id === "chat-thread") {
      element.dataset.nearBottom =
        element.scrollHeight - element.scrollTop - element.clientHeight < 80 ? "1" : "0";
    }
  },
  true
);

Alpine.data("galleryLightbox", () => ({
  open: false,
  scope: "album",
  albumImages: [],
  allImages: [],
  index: 0,
  pageSize: 10,
  lastFocus: null,

  get list() {
    return this.scope === "album" ? this.albumImages : this.allImages;
  },

  get current() {
    return this.list[this.index] || null;
  },

  readImage(node) {
    return {
      key: node.dataset.lightboxKey || "",
      src: node.dataset.lightboxSrc || "",
      caption: node.dataset.lightboxCaption || "",
      album: node.dataset.lightboxAlbum || "",
      owner: node.dataset.lightboxOwner || "",
      ownerName: node.dataset.lightboxOwnerName || "",
    };
  },

  openFrom(node) {
    const album = node.closest("[data-gallery-album]");
    this.allImages = Array.from(document.querySelectorAll("[data-lightbox-image]")).map((item) => this.readImage(item));
    this.albumImages = Array.from(album?.querySelectorAll("[data-lightbox-image]") || []).map((item) => this.readImage(item));
    this.scope = "album";
    const key = node.dataset.lightboxKey || "";
    this.index = Math.max(0, this.albumImages.findIndex((item) => item.key === key));
    this.lastFocus = document.activeElement;
    this.open = true;
    document.body.classList.add("gallery-lightbox-open");
    this.$nextTick(() => {
      document.querySelector("[data-lightbox-close]")?.focus({ preventScroll: true });
    });
  },

  close() {
    this.open = false;
    document.body.classList.remove("gallery-lightbox-open");
    this.$nextTick(() => this.lastFocus?.focus?.({ preventScroll: true }));
  },

  setScope(scope) {
    const key = this.current?.key;
    this.scope = scope;
    const found = this.list.findIndex((item) => item.key === key);
    this.index = found >= 0 ? found : 0;
  },

  next(delta) {
    if (this.list.length < 2) return;
    this.index = (this.index + delta + this.list.length) % this.list.length;
  },

  page(delta) {
    if (!this.list.length) return;
    this.index = Math.max(0, Math.min(this.list.length - 1, this.index + delta * this.pageSize));
  },

  onKey(event) {
    if (!this.open) return;
    if (event.key === "Escape") {
      this.close();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      this.next(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      this.next(1);
    } else if (event.key === "PageUp") {
      event.preventDefault();
      this.page(-1);
    } else if (event.key === "PageDown") {
      event.preventDefault();
      this.page(1);
    }
  },
}));

Alpine.data("gratitudeForm", () => ({
  addRow() {
    const total = this.$el.querySelector('input[name="form-TOTAL_FORMS"]');
    const template = this.$refs.emptyForm;
    const rows = this.$refs.rows;
    if (!total || !template || !rows) return;
    const index = Number(total.value);
    const wrapper = document.createElement("div");
    wrapper.innerHTML = template.innerHTML.replaceAll("__prefix__", String(index));
    const row = wrapper.firstElementChild;
    if (!row) return;
    rows.appendChild(row);
    total.value = index + 1;
    row.querySelector("textarea")?.focus();
  },
}));

Alpine.start();

(function () {
  const shield = document.getElementById("privacy-shield");
  if (!shield) {
    return;
  }

  const SALT_KEY = "czShieldSalt";
  const HASH_KEY = "czShieldHash";
  const authenticated = document.body.dataset.authenticated === "1";

  const setupBox = document.getElementById("shield-setup");
  const setupPin = document.getElementById("shield-setup-pin");
  const setupConfirm = document.getElementById("shield-setup-confirm");
  const setupSave = document.getElementById("shield-setup-save");
  const setupError = document.getElementById("shield-setup-error");
  const unlockBox = document.getElementById("shield-unlock");
  const unlockPin = document.getElementById("shield-pin-input");
  const unlockButton = document.getElementById("shield-unlock-button");
  const unlockError = document.getElementById("shield-unlock-error");
  const activateButton = document.getElementById("shield-activate");

  const settingsPin = document.getElementById("shield-settings-pin");
  const settingsConfirm = document.getElementById("shield-settings-confirm");
  const settingsSave = document.getElementById("shield-settings-save");
  const settingsStatus = document.getElementById("shield-settings-status");

  let active = false;
  let previousTitle = document.title;
  let syncTimer = null;
  let lastEscape = 0;

  function bytesToHex(bytes) {
    return Array.from(bytes)
      .map((value) => value.toString(16).padStart(2, "0"))
      .join("");
  }

  async function digest(text) {
    const encoded = new TextEncoder().encode(text);
    const hash = await crypto.subtle.digest("SHA-256", encoded);
    return bytesToHex(new Uint8Array(hash));
  }

  async function storePin(pin) {
    const salt = bytesToHex(crypto.getRandomValues(new Uint8Array(16)));
    const hash = await digest(`${salt}:${pin}`);
    localStorage.setItem(SALT_KEY, salt);
    localStorage.setItem(HASH_KEY, hash);
  }

  async function verifyPin(pin) {
    const salt = localStorage.getItem(SALT_KEY);
    const hash = localStorage.getItem(HASH_KEY);
    if (!salt || !hash) {
      return false;
    }
    return (await digest(`${salt}:${pin}`)) === hash;
  }

  function hasPin() {
    return Boolean(localStorage.getItem(SALT_KEY) && localStorage.getItem(HASH_KEY));
  }

  function syncSafeMode(value) {
    if (!authenticated) {
      return;
    }
    const token = document.querySelector('meta[name="csrf-token"]');
    fetch("/lounge/safe-mode/sync/", {
      method: "POST",
      credentials: "same-origin",
      keepalive: true,
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
        "X-CSRFToken": token ? token.content : "",
      },
      body: `active=${value}`,
    }).catch(() => {});
  }

  function showShield() {
    if (active) {
      return;
    }
    active = true;
    previousTitle = document.title;
    document.title = "Notizen";
    document.body.dataset.shieldActive = "1";
    shield.hidden = false;

    if (hasPin()) {
      setupBox.hidden = true;
      unlockBox.hidden = false;
    } else {
      setupBox.hidden = false;
      unlockBox.hidden = true;
    }

    if (syncTimer) {
      clearTimeout(syncTimer);
    }
    syncTimer = setTimeout(() => syncSafeMode("1"), 1500);
  }

  function hideShield() {
    active = false;
    shield.hidden = true;
    document.body.dataset.shieldActive = "0";
    document.title = previousTitle;
    if (syncTimer) {
      clearTimeout(syncTimer);
      syncTimer = null;
    }
    syncSafeMode("0");
  }

  async function setupNewPin(pin, confirmPin, errorNode) {
    if (pin.length < 4 || pin !== confirmPin) {
      if (errorNode) {
        errorNode.hidden = false;
      }
      return false;
    }
    await storePin(pin);
    if (errorNode) {
      errorNode.hidden = true;
    }
    return true;
  }

  if (setupSave) {
    setupSave.addEventListener("click", async () => {
      const saved = await setupNewPin(setupPin.value, setupConfirm.value, setupError);
      if (saved) {
        setupBox.hidden = true;
        unlockBox.hidden = false;
        unlockPin.focus();
      }
    });
  }

  if (unlockButton) {
    unlockButton.addEventListener("click", async () => {
      if (await verifyPin(unlockPin.value)) {
        unlockPin.value = "";
        unlockError.hidden = true;
        hideShield();
      } else {
        unlockError.hidden = false;
      }
    });
  }

  if (settingsSave) {
    settingsSave.addEventListener("click", async () => {
      const saved = await setupNewPin(
        settingsPin.value,
        settingsConfirm.value,
        settingsStatus
      );
      settingsPin.value = "";
      settingsConfirm.value = "";
      if (settingsStatus) {
        settingsStatus.hidden = false;
        settingsStatus.textContent = saved
          ? "PIN lokal gespeichert. Esc zweimal aktiviert den Shield."
          : "PINs stimmen nicht überein oder sind zu kurz.";
        settingsStatus.classList.toggle("text-red-300", !saved);
        settingsStatus.classList.toggle("text-emerald-300", saved);
      }
    });
  }

  if (activateButton) {
    activateButton.addEventListener("click", showShield);
  }

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || active) {
      return;
    }
    const now = Date.now();
    if (now - lastEscape < 800) {
      lastEscape = 0;
      showShield();
    } else {
      lastEscape = now;
    }
  });
})();


if ("serviceWorker" in navigator && window.isSecureContext) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  });
}


syncAppBadge();
