// OfferChat client helpers. Pages work without this file; it only adds feedback.
(function () {
  "use strict";
  document.documentElement.classList.add("js");

  var TOAST_MS = 4000;

  // Prevent repeated AI submissions while the normal POST is navigating.
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.matches("[data-summary-form]") || event.defaultPrevented) return;
    if (form.dataset.submitting === "true") {
      event.preventDefault();
      return;
    }
    var button = form.querySelector('button[type="submit"]');
    if (!button) return;
    form.dataset.submitting = "true";
    form.setAttribute("aria-busy", "true");
    button.dataset.originalLabel = button.textContent;
    button.disabled = true;
    button.textContent = "Summarizing…";
  });

  // Back/forward navigation may restore the disabled button from browser cache.
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("[data-summary-form]").forEach(function (form) {
      delete form.dataset.submitting;
      form.removeAttribute("aria-busy");
      var button = form.querySelector('button[type="submit"]');
      if (button && button.dataset.originalLabel) {
        button.disabled = false;
        button.textContent = button.dataset.originalLabel;
        delete button.dataset.originalLabel;
      }
    });
  });

  function dismiss(el) {
    el.classList.add("is-leaving");
    setTimeout(function () { el.remove(); }, 220);
  }

  function toast(message, kind) {
    var stack = document.getElementById("toast-stack");
    if (!stack || !message) return;
    var el = document.createElement("div");
    el.className = "oc-toast" + (kind === "error" ? " oc-toast--error" : "");
    el.setAttribute("role", kind === "error" ? "alert" : "status");
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(function () { dismiss(el); }, TOAST_MS);
  }

  window.OfferChat = { toast: toast };

  var SAVE_ERROR = "Couldn't save. Check your connection and try again.";
  var LOAD_ERROR = "Couldn't load results. Check your connection and try again.";
  var SESSION_CHANGED = "Your session changed. Reload the page and try again.";

  function closeStageMenus(except) {
    document.querySelectorAll("details.stage-menu[open]").forEach(function (menu) {
      if (menu !== except) menu.removeAttribute("open");
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("#toast-stack .oc-toast").forEach(function (el) {
      setTimeout(function () { dismiss(el); }, TOAST_MS);
    });

    // Server-sent toasts: HX-Trigger: {"toast": "Stage updated"}
    document.body.addEventListener("toast", function (event) {
      toast(event.detail && event.detail.value);
    });

    // Failed htmx requests leave the page as it was and say so.
    function onFailure(event) {
      var detail = event.detail || {};
      if (detail.xhr && detail.xhr.status === 403) {
        toast(SESSION_CHANGED, "error");
        return;
      }
      var verb = (detail.requestConfig && detail.requestConfig.verb) || "get";
      toast(verb === "get" ? LOAD_ERROR : SAVE_ERROR, "error");
    }
    document.body.addEventListener("htmx:responseError", onFailure);
    document.body.addEventListener("htmx:sendError", onFailure);

    // Session ended (the request was redirected to the login page): go to a real login
    // page instead of swapping the login form into the list.
    document.body.addEventListener("htmx:beforeSwap", function (event) {
      var xhr = event.detail && event.detail.xhr;
      if (xhr && xhr.responseURL && xhr.responseURL.indexOf("/login/") !== -1) {
        event.detail.shouldSwap = false;
        window.location.href = "/login/?next=" + encodeURIComponent(window.location.pathname + window.location.search);
      }
    });

    // After an inline stage change, put focus back on the same stage control,
    // so keyboard users don't restart from the top of the page. If the row left
    // the list (it no longer matches the filter), focus the row now in its place,
    // else the last row, else the search box.
    var refocusId = null;
    var refocusIndex = -1;
    document.body.addEventListener("htmx:beforeRequest", function (event) {
      var form = event.detail && event.detail.elt;
      var host = form && form.closest && form.closest(".stage-popover") && form.closest(".contact-row, .stage-panel");
      refocusId = host ? host.id : null;
      refocusIndex = host && host.classList.contains("contact-row")
        ? Array.prototype.indexOf.call(document.querySelectorAll(".contact-row"), host)
        : -1;
    });
    document.body.addEventListener("htmx:afterSettle", function () {
      if (!refocusId) return;
      var host = document.getElementById(refocusId);
      if (!host && refocusIndex >= 0) {
        var rows = document.querySelectorAll(".contact-row");
        host = rows[Math.min(refocusIndex, rows.length - 1)] || null;
      }
      refocusId = null;
      refocusIndex = -1;
      var target = host
        ? host.querySelector("summary.stage-trigger")
        : document.querySelector('input[name="q"]');
      if (target) target.focus();
    });

    // Ignoring an AI follow-up suggestion only removes it from this page; nothing is sent.
    document.addEventListener("click", function (event) {
      var button = event.target.closest && event.target.closest("[data-ignore-suggestion]");
      if (!button) return;
      var row = button.closest(".suggestion-row");
      var list = row && row.parentElement;
      if (!row) return;
      var next = row.nextElementSibling || row.previousElementSibling;
      row.remove();
      var focusTarget = next && next.querySelector("button, a");
      if (!focusTarget && list) {
        var panel = list.closest("section");
        if (panel) panel.remove();
        focusTarget = document.getElementById("summary-title");
        if (focusTarget) focusTarget.setAttribute("tabindex", "-1");
      }
      if (focusTarget) focusTarget.focus();
    });

    // On touch devices, hide the bottom tab bar while the on-screen keyboard is up
    // (a text field has focus), so it doesn't cover what you're typing.
    var coarse = window.matchMedia && window.matchMedia("(pointer: coarse)");
    var TYPING = "input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=submit]), textarea";
    document.addEventListener("focusin", function (event) {
      if (coarse && coarse.matches && event.target.matches(TYPING)) document.body.classList.add("kbd-open");
    });
    document.addEventListener("focusout", function () {
      setTimeout(function () {
        var active = document.activeElement;
        if (!active || !active.matches(TYPING)) document.body.classList.remove("kbd-open");
      }, 60);
    });

    // Drop any htmx history snapshots when logging out (belt and braces; the cache is off).
    document.addEventListener("submit", function (event) {
      var action = event.target.getAttribute("action") || "";
      if (/\/logout\/$/.test(action)) {
        try { window.localStorage.removeItem("htmx-history-cache"); } catch (e) { /* storage blocked */ }
      }
    });

    // Stage menus: one open at a time; close on outside click or Escape.
    document.addEventListener("toggle", function (event) {
      var menu = event.target;
      if (menu.matches && menu.matches("details.stage-menu") && menu.open) closeStageMenus(menu);
    }, true);
    document.addEventListener("click", function (event) {
      // Outside a menu, or on the phone sheet's backdrop (the <details> itself): close.
      var menu = event.target.closest("details.stage-menu");
      if (!menu || event.target === menu) closeStageMenus(null);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape") return;
      var open = document.querySelector("details.stage-menu[open]");
      if (open) {
        open.removeAttribute("open");
        var summary = open.querySelector("summary");
        if (summary) summary.focus();
      }
    });
  });
})();
