(() => {
  const body = document.body;
  const entryPath = body.dataset.entryPath || "";
  const form = document.getElementById("chat-form");
  const messageList = document.getElementById("message-list");
  const emailInput = document.getElementById("school-email");
  const questionInput = document.getElementById("question");
  const submitBtn = document.getElementById("submit-btn");
  const formError = document.getElementById("form-error");

  if (!form || !messageList || !emailInput || !questionInput || !submitBtn || !entryPath) {
    return;
  }

  const loginCard = document.getElementById("login-card");
  const loginForm = document.getElementById("login-form");
  const loginInput = document.getElementById("login-user-id");
  const loginError = document.getElementById("login-error");
  const chatPanel = document.getElementById("chat-panel");
  const activeEmailKey = `unmc-chat:${entryPath}:active-email`;
  const userIdKey = "unmc-chat:user-id";
  const openingNodes = [...messageList.childNodes].map((node) => node.cloneNode(true));
  let sessionId = "";
  let sessionEmail = "";
  let resumeToken = 0;
  let pendingResume = Promise.resolve(false);
  let sending = false;
  let composerGeneration = 0;

  function normalizeUserId(value) {
    return value.trim().toLowerCase().replace(/\s+/g, " ");
  }

  function storageKeyFor(email) {
    return `unmc-chat:${entryPath}:${normalizeUserId(email)}`;
  }

  function isUserId(value) {
    const userId = normalizeUserId(value);
    return userId.length > 0 && userId.length <= 120;
  }

  function scrollTranscript() {
    messageList.scrollTop = messageList.scrollHeight;
    const last = messageList.lastElementChild;
    if (last) {
      last.scrollIntoView({ block: "end" });
    }
  }

  function resetToOpening() {
    messageList.replaceChildren(...openingNodes.map((node) => node.cloneNode(true)));
    scrollTranscript();
  }

  function showError(text) {
    if (!formError) return;
    formError.hidden = false;
    formError.textContent = text;
  }

  function clearError() {
    if (!formError) return;
    formError.hidden = true;
    formError.textContent = "";
  }

  function detailMessage(detail) {
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item) => (typeof item === "object" && item?.msg ? item.msg : String(item)))
        .join(" ");
    }
    return "Please check the user ID and try again.";
  }

  function pageKey(location) {
    const raw = String(location || "").trim();
    if (!/^https?:\/\//i.test(raw)) return "";
    try {
      const url = new URL(raw);
      url.hash = "";
      if (url.pathname.length > 1) url.pathname = url.pathname.replace(/\/+$/, "");
      return `${url.protocol}//${url.host.toLowerCase()}${url.pathname}${url.search}`;
    } catch {
      return raw.split("#")[0].replace(/\/+$/, "").toLowerCase();
    }
  }

  function uniqueCitations(citations) {
    const seen = new Set();
    const unique = [];
    for (const citation of citations) {
      const key = pageKey(citation && citation.location);
      if (key) {
        if (seen.has(key)) continue;
        seen.add(key);
      }
      unique.push(citation);
    }
    return unique;
  }

  function appendBubble(role, content, citations) {
    const article = document.createElement("article");
    article.className = role === "user" ? "bubble bubble-user" : "bubble bubble-assistant";
    article.dataset.role = role;

    const label = document.createElement("span");
    label.className = "bubble-role";
    label.textContent = role === "user" ? "You" : "Assistant";

    const paragraph = document.createElement("p");
    paragraph.textContent = content;

    article.append(label, paragraph);

    const sources = uniqueCitations(Array.isArray(citations) ? citations : []);
    if (sources.length) {
      const list = document.createElement("ul");
      list.className = "bubble-sources";
      for (const citation of sources) {
        const item = document.createElement("li");
        const title = citation.title || citation.source_id || "source";
        if (citation.location && String(citation.location).startsWith("http")) {
          const link = document.createElement("a");
          link.href = String(citation.location).split("#")[0];
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = title;
          item.append(link);
        } else {
          item.textContent = title;
        }
        list.append(item);
      }
      article.append(list);
    }

    messageList.append(article);
    scrollTranscript();
    return article;
  }

  function renderTranscript(messages) {
    messageList.replaceChildren();
    for (const message of messages) {
      if (!message || (message.role !== "user" && message.role !== "assistant")) continue;
      appendBubble(message.role, message.content || "", message.citations);
    }
    if (!messageList.childElementCount) {
      resetToOpening();
    }
  }

  function rememberSession() {
    const email = sessionEmail || normalizeUserId(emailInput.value);
    if (!email) return;
    sessionStorage.setItem(activeEmailKey, email);
    const key = storageKeyFor(email);
    if (!sessionId) {
      sessionStorage.removeItem(key);
      return;
    }
    sessionStorage.setItem(key, JSON.stringify({ sessionId, email }));
  }

  async function loadTranscript(email, nextSessionId, token) {
    const response = await fetch(
      `/api/v1/chat/${encodeURIComponent(entryPath)}/sessions/${encodeURIComponent(nextSessionId)}`,
      { headers: { "X-School-Email": email } },
    );
    if (token !== resumeToken) return false;
    if (!response.ok) {
      sessionId = "";
      sessionEmail = email;
      resetToOpening();
      sessionStorage.removeItem(storageKeyFor(email));
      return true;
    }
    const payload = await response.json().catch(() => ({}));
    if (token !== resumeToken) return false;
    sessionId = payload.session_id || nextSessionId;
    sessionEmail = email;
    if (Array.isArray(payload.messages) && payload.messages.length) {
      renderTranscript(payload.messages);
    } else {
      resetToOpening();
    }
    rememberSession();
    return true;
  }

  async function resumeForEmail(rawEmail) {
    const email = normalizeUserId(rawEmail);
    const token = ++resumeToken;
    if (!isUserId(email)) {
      return false;
    }
    sessionStorage.setItem(activeEmailKey, email);
    const response = await fetch(`/api/v1/chat/${encodeURIComponent(entryPath)}/sessions`, {
      headers: { "X-School-Email": email },
    });
    if (token !== resumeToken) return false;
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      showError(detailMessage(payload.detail));
      return false;
    }
    clearError();
    const sessions = Array.isArray(payload.sessions) ? payload.sessions : [];
    const latest = sessions[0];
    if (!latest || !latest.session_id) {
      sessionId = "";
      sessionEmail = email;
      resetToOpening();
      sessionStorage.removeItem(storageKeyFor(email));
      return true;
    }
    return loadTranscript(email, latest.session_id, token);
  }

  function showLogin(message) {
    if (loginCard) loginCard.hidden = false;
    if (chatPanel) chatPanel.hidden = true;
    if (loginError) {
      loginError.hidden = !message;
      loginError.textContent = message || "";
    }
  }

  function showChat(email) {
    emailInput.value = email;
    emailInput.readOnly = true;
    if (loginCard) loginCard.hidden = true;
    if (chatPanel) chatPanel.hidden = false;
    clearError();
  }

  function localGet(key) {
    try {
      return localStorage.getItem(key) || "";
    } catch {
      return "";
    }
  }

  function localSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      // This tab still keeps the id in sessionStorage.
    }
  }

  function readSavedUserId() {
    const candidates = [
      sessionStorage.getItem(activeEmailKey),
      localGet(userIdKey),
      localGet("unmc_rag_email"),
    ];
    for (const value of candidates) {
      if (value && isUserId(value)) return normalizeUserId(value);
    }
    return "";
  }

  function rememberUserId(email) {
    localSet(userIdKey, email);
    sessionStorage.setItem(activeEmailKey, email);
  }

  function clearQuestion() {
    const generation = ++composerGeneration;
    const wipe = () => {
      if (generation !== composerGeneration) return;
      questionInput.value = "";
    };
    wipe();
    setTimeout(wipe, 0);
  }

  function restoreQuestion(text) {
    composerGeneration += 1;
    questionInput.value = text;
  }

  function scheduleResume(rawEmail) {
    submitBtn.disabled = true;
    pendingResume = resumeForEmail(rawEmail).finally(() => {
      if (!sending) submitBtn.disabled = false;
    });
    return pendingResume;
  }

  questionInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError();
    if (sending) return;

    const email = normalizeUserId(emailInput.value);
    const message = questionInput.value.trim();
    if (!message) return;
    if (!isUserId(email)) {
      showError("Use a valid user ID.");
      return;
    }

    sending = true;
    clearQuestion();
    submitBtn.disabled = true;
    submitBtn.textContent = "Sending…";
    const userBubble = appendBubble("user", message);
    const pending = appendBubble("assistant", "…");

    try {
      await pendingResume;
      if (sessionEmail !== email) {
        const ready = await scheduleResume(email);
        if (!ready) {
          userBubble.remove();
          pending.remove();
          restoreQuestion(message);
          return;
        }
      }

      const response = await fetch(`/api/v1/chat/${encodeURIComponent(entryPath)}/messages`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-School-Email": email,
        },
        body: JSON.stringify({
          message,
          session_id: sessionId || null,
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        userBubble.remove();
        pending.remove();
        if (response.status === 404) {
          sessionId = "";
          sessionEmail = email;
          rememberSession();
        }
        showError(detailMessage(payload.detail));
        restoreQuestion(message);
        return;
      }

      sessionId = payload.session_id || sessionId;
      sessionEmail = email;
      rememberSession();
      const answer = typeof payload.answer === "string" ? payload.answer.trim() : "";
      const answerText =
        answer || "I cannot answer that. Please try a campus student-services question.";
      pending.remove();
      appendBubble("assistant", answerText, payload.citations);
    } catch (error) {
      const note = pending.querySelector("p");
      if (note) {
        note.textContent = "I couldn’t reach the assistant just now. Please try again.";
      }
      showError(error instanceof Error ? error.message : "Network error. Please try again.");
    } finally {
      sending = false;
      submitBtn.disabled = false;
      submitBtn.textContent = "Send";
      questionInput.focus();
    }
  });

  if (loginForm && loginInput) {
    loginForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const email = normalizeUserId(loginInput.value);
      if (!isUserId(email)) {
        showLogin("Use a valid user ID.");
        return;
      }
      rememberUserId(email);
      showChat(email);
      scheduleResume(email).catch(() => {
        showError("I couldn’t look up that conversation. Please try again.");
      });
    });
  }

  const savedEmail = readSavedUserId();
  if (savedEmail) {
    rememberUserId(savedEmail);
    showChat(savedEmail);
    scheduleResume(savedEmail).catch(() => {
      showError("I couldn’t look up that conversation. Please try again.");
    });
  } else {
    showLogin();
  }
})();
