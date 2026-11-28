/* Progressive UI enhancements for IncidentOps (theme toggle, shortcuts, clipboard, counters) */
(function () {
  "use strict";

  var THEME_KEY = "incidentops-theme";

  function applyTheme(theme) {
    var normalized = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = normalized;
    var toggleBtn = document.getElementById("theme-toggle");
    if (toggleBtn) {
      var isLight = normalized === "light";
      toggleBtn.setAttribute("aria-pressed", String(isLight));
      toggleBtn.setAttribute(
        "aria-label",
        isLight ? "Switch to dark theme" : "Switch to light theme"
      );
      toggleBtn.setAttribute(
        "title",
        isLight ? "Switch to dark SOC theme" : "Switch to light theme"
      );
    }
  }

  function initThemeToggle() {
    var saved = null;
    try {
      saved = window.localStorage.getItem(THEME_KEY);
    } catch (_) {
      saved = null;
    }
    applyTheme(saved || document.documentElement.dataset.theme || "dark");

    var toggleBtn = document.getElementById("theme-toggle");
    if (!toggleBtn) return;

    toggleBtn.addEventListener("click", function () {
      var current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
      var next = current === "light" ? "dark" : "light";
      applyTheme(next);
      try {
        window.localStorage.setItem(THEME_KEY, next);
      } catch (_) {
        /* ignore storage errors in restricted contexts */
      }
    });
  }

  function initFlashDismissals() {
    document.addEventListener("click", function (event) {
      var closeBtn = event.target.closest(".flash-close");
      if (!closeBtn) return;
      var toast = closeBtn.closest(".flash");
      if (!toast) return;
      toast.classList.add("is-dismissing");
      window.setTimeout(function () {
        if (toast.parentNode) {
          toast.parentNode.removeChild(toast);
        }
      }, 150);
    });
  }

  function initCopyButtons() {
    document.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-copy-text]");
      if (!btn) return;
      var value = btn.getAttribute("data-copy-text");
      if (!value) return;

      var labelEl = btn.querySelector("[data-copy-label]") || btn;
      var originalText = labelEl.textContent;

      function markCopied() {
        btn.classList.add("is-copied");
        labelEl.textContent = "Copied";
        window.setTimeout(function () {
          btn.classList.remove("is-copied");
          labelEl.textContent = originalText;
        }, 1500);
      }

      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        navigator.clipboard.writeText(value).then(markCopied).catch(function () {
          fallbackCopy(value, markCopied);
        });
      } else {
        fallbackCopy(value, markCopied);
      }
    });
  }

  function fallbackCopy(text, onSuccess) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      if (document.execCommand("copy")) {
        onSuccess();
      }
    } catch (_) {
      /* ignore */
    }
    document.body.removeChild(area);
  }

  function initCharCounters() {
    var counters = document.querySelectorAll("[data-char-count-for]");
    counters.forEach(function (counter) {
      var targetId = counter.getAttribute("data-char-count-for");
      var field = targetId ? document.getElementById(targetId) : null;
      if (!field) return;

      var maxLen = parseInt(field.getAttribute("maxlength") || "0", 10);

      function refresh() {
        var len = field.value.length;
        counter.textContent = maxLen > 0 ? len + " / " + maxLen : String(len);
        if (maxLen > 0 && len > maxLen * 0.9) {
          counter.classList.add("is-near-limit");
        } else {
          counter.classList.remove("is-near-limit");
        }
      }

      refresh();
      field.addEventListener("input", refresh);
    });
  }

  function isEditableTarget(el) {
    if (!el) return false;
    var tag = el.tagName;
    return (
      tag === "INPUT" ||
      tag === "TEXTAREA" ||
      tag === "SELECT" ||
      el.isContentEditable
    );
  }

  function initKeyboardShortcuts() {
    document.addEventListener("keydown", function (event) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (isEditableTarget(event.target)) return;

      if (event.key === "/") {
        var searchInput = document.getElementById("filter-q");
        if (searchInput) {
          event.preventDefault();
          searchInput.focus();
          searchInput.select();
        }
      } else if (event.key === "n" && !event.shiftKey) {
        var newLink = document.querySelector("[data-shortcut-new]");
        if (newLink && newLink.getAttribute("href")) {
          window.location.href = newLink.getAttribute("href");
        }
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initThemeToggle();
    initFlashDismissals();
    initCopyButtons();
    initCharCounters();
    initKeyboardShortcuts();
  });
})();
