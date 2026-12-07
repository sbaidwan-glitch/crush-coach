// Glue for the coach chat.
//
// Sending: the form (and each Retry button) posts to ".../coach/stream" and the answer
// is shown AS IT IS WRITTEN. The server sends one JSON object per line:
//   step    what the coach is doing now (shown in the working slot)
//   text    the answer so far, already rendered as safe HTML
//   reset   the model started over; clear the text
//   done    the finished answer, as the HTML for the thread
//   failed  what failed, as the HTML for the thread (with a Retry button)
//   rejected  nothing was saved (too long, over the daily limit): a plain message
// The member's message is shown at once and never removed by a failure.
//
// "Recommend" and "Plan my next steps" under the latest answer post one fixed message the
// same way; a plan's prompt box has a Copy button (shown here: it needs JavaScript).
//
// Without fetch streaming (or JavaScript) the forms post normally and the server
// answers the old way: htmx for the main form, a redirect for Retry.
(function () {
  var WORKING_TEXT = "Searching the Drive index…";
  var canStream = !!(window.fetch && window.ReadableStream && window.TextDecoder);
  var busy = false;

  function byId(id) {
    return document.getElementById(id);
  }

  function showError(text) {
    var box = byId("coach-error");
    var message = byId("coach-error-text");
    if (box && message) {
      message.textContent = text;
      box.hidden = false;
    }
  }

  function hideError() {
    var box = byId("coach-error");
    if (box) box.hidden = true;
  }

  function setStatus(text) {
    var status = byId("coach-status");
    // Only touch the live region when the text changes, so it isn't re-announced.
    if (status && status.textContent !== text) status.textContent = text;
  }

  function showPending(visible) {
    var pending = byId("coach-pending");
    if (pending) pending.hidden = !visible;
  }

  function echoMemberMessage(text) {
    var template = byId("coach-user-template");
    var pending = byId("coach-pending");
    if (!template || !pending) return null;
    // "No messages yet" is no longer true.
    var empty = document.querySelector("#coach-log .empty");
    if (empty) empty.parentNode.removeChild(empty);
    var node = template.content.firstElementChild.cloneNode(true);
    // Plain text only: the member's message is data, never parsed as markup.
    node.querySelector(".msg-body").textContent = text;
    pending.parentNode.insertBefore(node, pending);
    return node;
  }

  // The coach's answer while it is being written: the same markup as a finished one,
  // marked busy so screen readers wait for the final version instead of reading every
  // partial update.
  function liveArticle() {
    var live = byId("coach-live");
    if (live) return live;
    var pending = byId("coach-pending");
    if (!pending) return null;
    live = document.createElement("article");
    live.id = "coach-live";
    live.className = "msg msg--coach";
    live.setAttribute("aria-busy", "true");
    var who = document.createElement("div");
    who.className = "msg__who";
    who.textContent = "Coach";
    live.appendChild(who);
    var body = document.createElement("div");
    body.className = "msg-md";
    live.appendChild(body);
    pending.parentNode.insertBefore(live, pending);
    return live;
  }

  function removeLive() {
    var live = byId("coach-live");
    if (live) live.parentNode.removeChild(live);
  }

  function insertHtml(html) {
    var pending = byId("coach-pending");
    // A newer message makes any earlier "Recommend" and "Plan my next steps" buttons
    // stale; the new answer brings its own.
    var stale = document.querySelectorAll(".coach-actions, [data-coach-recommend], [data-coach-plan]");
    for (var i = 0; i < stale.length; i++) {
      if (stale[i].parentNode) stale[i].parentNode.removeChild(stale[i]);
    }
    if (pending) pending.insertAdjacentHTML("beforebegin", html);
    showCopyButtons();
  }

  // The Copy buttons in a plan's prompt box do nothing without JavaScript, so the page
  // sends them hidden and they are shown here.
  function showCopyButtons() {
    var buttons = document.querySelectorAll("[data-copy-target][hidden]");
    for (var i = 0; i < buttons.length; i++) buttons[i].hidden = false;
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      var ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (err) {
        ok = false;
      }
      document.body.removeChild(area);
      if (ok) resolve();
      else reject(new Error("copy failed"));
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-copy-target]");
    if (!button) return;
    var source = byId(button.getAttribute("data-copy-target"));
    var bar = button.closest(".promptbox__bar");
    var status = bar ? bar.querySelector("[data-copy-status]") : null;
    if (!source) return;
    copyText(source.textContent).then(
      function () {
        if (status) status.textContent = "Copied to the clipboard.";
        button.textContent = "Copied";
        window.setTimeout(function () {
          button.textContent = "Copy";
          if (status) status.textContent = "";
        }, 2500);
      },
      function () {
        // Say so, and leave the text selected so it can be copied by hand.
        if (status) status.textContent = "Couldn't copy. Select the text and copy it yourself.";
        var range = document.createRange();
        range.selectNodeContents(source);
        var selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
    );
  });
  showCopyButtons();

  function setBusy(on) {
    busy = on;
    var fields = document.querySelector("#coach-form fieldset");
    if (fields) fields.disabled = on;
    var retries = document.querySelectorAll(
      "[data-coach-retry] button, [data-coach-recommend] button, [data-coach-plan] button"
    );
    for (var i = 0; i < retries.length; i++) retries[i].disabled = on;
  }

  function handle(event, state) {
    switch (event.type) {
      case "step":
        setStatus(event.text);
        break;
      case "text": {
        var live = liveArticle();
        if (!live) break;
        showPending(false);
        live.querySelector(".msg-md").innerHTML = event.html;
        state.sawText = true;
        break;
      }
      case "reset": {
        var existing = byId("coach-live");
        if (existing) existing.querySelector(".msg-md").innerHTML = "";
        showPending(true);
        break;
      }
      case "done":
        removeLive();
        insertHtml(event.html);
        state.finished = true;
        if (!state.keepBox) {
          var box = byId("coach-message");
          if (box) box.value = "";
        }
        break;
      case "failed":
        removeLive();
        insertHtml(event.html);
        state.finished = true;
        if (!state.keepBox) {
          // The message is saved in the thread now; Retry sends it again.
          var field = byId("coach-message");
          if (field) field.value = "";
        }
        break;
      case "rejected":
        removeLive();
        showError(event.message);
        state.finished = true;
        state.rejected = true;
        break;
    }
  }

  function readLines(response, state) {
    var reader = response.body.getReader();
    var decoder = new TextDecoder();
    var buffer = "";

    function lines(final) {
      var parts = buffer.split("\n");
      buffer = final ? "" : parts.pop();
      if (final && parts[parts.length - 1] === "") parts.pop();
      parts.forEach(function (line) {
        if (!line.trim()) return;
        try {
          handle(JSON.parse(line), state);
        } catch (err) {
          /* a damaged line is skipped; the final line decides the outcome */
        }
      });
    }

    function pump() {
      return reader.read().then(function (result) {
        if (result.done) {
          buffer += decoder.decode();
          lines(true);
          return;
        }
        buffer += decoder.decode(result.value, { stream: true });
        lines(false);
        return pump();
      });
    }
    return pump();
  }

  function send(form, isRetry, isRecommend, isPlan) {
    if (busy) return;
    var body = new URLSearchParams();
    var echoed = null;
    if (isRecommend || isPlan) {
      // These buttons send one fixed message; the text box is left alone.
      body.set(isPlan ? "plan" : "recommend", "1");
      echoed = echoMemberMessage(form.getAttribute("data-message") || "");
    } else if (isRetry) {
      body.set("retry", form.querySelector('input[name="retry"]').value);
      var failed = form.closest("[data-failed]");
      if (failed) failed.parentNode.removeChild(failed);
    } else {
      var field = byId("coach-message");
      var text = field ? field.value.trim() : "";
      if (!text) return;
      body.set("message", text);
      echoed = echoMemberMessage(text);
    }
    hideError();
    setBusy(true);
    setStatus(WORKING_TEXT);
    showPending(true);

    var state = {
      isRetry: isRetry,
      keepBox: isRetry || isRecommend || isPlan,
      sawText: false,
      finished: false,
      rejected: false,
    };
    var url = form.getAttribute("action") + "/stream";
    fetch(url, {
      method: "POST",
      body: body,
      headers: { Accept: "application/x-ndjson" },
      credentials: "same-origin",
    })
      .then(function (response) {
        if (!response.ok || !response.body) {
          throw new Error("http " + response.status);
        }
        return readLines(response, state);
      })
      .then(function () {
        if (!state.finished) {
          throw new Error("the answer ended early");
        }
        if (state.rejected && echoed && echoed.parentNode) {
          // Nothing was saved; the text is still in the box, so show it only once.
          echoed.parentNode.removeChild(echoed);
        }
      })
      .catch(function () {
        removeLive();
        if (echoed && echoed.parentNode && !state.sawText) {
          echoed.parentNode.removeChild(echoed);
        }
        showError(
          state.sawText
            ? "The connection dropped before the answer finished. Reload the page to see what was saved."
            : "Couldn't reach the server. Your message is still in the box; check your connection and send it again."
        );
      })
      .then(function () {
        showPending(false);
        setStatus("");
        setBusy(false);
        var box = byId("coach-message");
        if (box) box.focus();
      });
  }

  // Capture phase, so this runs before htmx sees the submit and stops it: the stream
  // replaces htmx for sending. Where streaming isn't available the event goes on.
  document.addEventListener(
    "submit",
    function (event) {
      if (!canStream) return;
      var form = event.target;
      var isRetry = form.hasAttribute && form.hasAttribute("data-coach-retry");
      var isRecommend =
        form.hasAttribute && form.hasAttribute("data-coach-recommend");
      var isPlan = form.hasAttribute && form.hasAttribute("data-coach-plan");
      if (form.id !== "coach-form" && !isRetry && !isRecommend && !isPlan) return;
      event.preventDefault();
      event.stopPropagation();
      send(form, isRetry, isRecommend, isPlan);
    },
    true
  );

  // Enter sends, Shift+Enter adds a new line. The Ask button still works. Other
  // Enter combinations (Ctrl, Alt, Cmd) and Enter while an input method is composing
  // text (event.isComposing, keyCode 229) are left alone. requestSubmit() goes through
  // the form's normal submit event, so streaming, htmx and validation all behave
  // exactly as when the button is clicked.
  document.addEventListener("keydown", function (event) {
    var field = event.target;
    if (!field || field.id !== "coach-message") return;
    if (event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    if (busy || !field.value.trim()) return;
    var form = field.form;
    if (!form) return;
    if (form.requestSubmit) form.requestSubmit();
    else form.submit();
  });

  // --- the htmx path, for browsers that can't stream ---

  function isCoachForm(event) {
    var elt = event.detail && event.detail.elt;
    return !!elt && elt.id === "coach-form";
  }

  document.body.addEventListener("htmx:beforeRequest", function (event) {
    if (!isCoachForm(event)) return;
    hideError();
    var field = byId("coach-message");
    var text = field ? field.value.trim() : "";
    if (text) echoMemberMessage(text);
    setStatus(WORKING_TEXT);
    showPending(true);
  });

  // Runs on success, server error and network failure alike.
  document.body.addEventListener("htmx:afterRequest", function (event) {
    if (!isCoachForm(event)) return;
    showPending(false);
    setStatus("");
    // htmx re-enables the form as the request ends; focus after that.
    window.setTimeout(function () {
      var field = byId("coach-message");
      if (field) field.focus();
    }, 0);
  });

  document.body.addEventListener("htmx:sendError", function () {
    showError("Couldn't reach the server. Check your connection and try again.");
  });
  document.body.addEventListener("htmx:responseError", function () {
    showError("The coach hit a server problem. Try again in a moment.");
  });
  // The server sends this only after a successful answer; on a failure the
  // message stays in the box so it can be sent again.
  document.body.addEventListener("coachSent", function () {
    var box = byId("coach-message");
    if (box) box.value = "";
  });

  // A link to /tasks/CODE#coach lands on the coach with the message
  // box ready to type in. Nothing is sent.
  function focusCoachFromHash() {
    if (window.location.hash !== "#coach") return;
    var field = byId("coach-message");
    if (field) field.focus();
  }
  // The browser's own jump to #coach (which clears focus) comes after this script runs, so focus
  // again once the page has loaded as well.
  focusCoachFromHash();
  window.addEventListener("load", focusCoachFromHash);
  // A task page opens ready to type to the coach, without scrolling away from the title.
  // Not on touch screens, where focusing a field can bring up the keyboard.
  window.addEventListener("load", function () {
    var field = byId("coach-message");
    if (!field || window.location.hash || document.activeElement !== document.body) return;
    if (window.matchMedia("(pointer: fine)").matches) field.focus({ preventScroll: true });
  });
  window.addEventListener("hashchange", focusCoachFromHash);
})();
