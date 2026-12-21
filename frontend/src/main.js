import "./style.css";

import Alpine from "alpinejs";
import htmx from "htmx.org";

window.htmx = htmx;
window.Alpine = Alpine;

Alpine.store("live", { paused: false });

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
    window.addEventListener("keydown", this.shortcutHandler);
    window.addEventListener("keydown", this.escapeHandler, true);
    this.$watch("query", () => this.scheduleSearch());
  },

  destroy() {
    if (this.shortcutHandler) {
      window.removeEventListener("keydown", this.shortcutHandler);
    }
    if (this.escapeHandler) {
      window.removeEventListener("keydown", this.escapeHandler, true);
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
