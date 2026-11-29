(function () {
  const userList = document.getElementById("user-list");
  const transcript = document.getElementById("transcript");
  const statusNode = document.getElementById("admin-status");
  let users = [];
  let selectedUserId = "";
  let selectedThreadKey = "";

  loadUsers();

  async function loadUsers() {
    try {
      const response = await fetch("/api/v1/admin/users", { cache: "no-store" });
      if (!response.ok) {
        throw new Error("load failed");
      }
      const payload = await response.json();
      users = Array.isArray(payload.users) ? payload.users : [];
      if (!users.some((user) => user.user_id === selectedUserId)) {
        selectedUserId = users.length ? users[0].user_id : "";
        selectedThreadKey = "";
      }
      renderUsers();
      setStatus(summaryText());
      const user = currentUser();
      if (!user) {
        renderEmpty("No conversations yet.");
        return;
      }
      const thread = user.threads.find((item) => threadKey(item) === selectedThreadKey) || user.threads[0];
      if (thread) {
        await openThread(thread);
      }
    } catch (_error) {
      setStatus("Could not load the records.", true);
      renderEmpty("Conversations are unavailable right now.");
    }
  }

  function currentUser() {
    return users.find((user) => user.user_id === selectedUserId) || null;
  }

  function summaryText() {
    const threads = users.reduce((total, user) => total + Number(user.thread_count || 0), 0);
    const messages = users.reduce((total, user) => total + Number(user.message_count || 0), 0);
    return (
      countLabel(users.length, "user ID", "user IDs") +
      ", " +
      countLabel(threads, "conversation", "conversations") +
      ", " +
      countLabel(messages, "interaction", "interactions") +
      "."
    );
  }

  function countLabel(count, singular, plural) {
    const amount = Number(count || 0);
    return amount + " " + (amount === 1 ? singular : plural);
  }

  function renderUsers() {
    userList.replaceChildren();
    if (!users.length) {
      userList.appendChild(note("No user IDs yet."));
      return;
    }
    users.forEach((user) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "user-button" + (user.user_id === selectedUserId ? " is-active" : "");
      const name = document.createElement("span");
      name.className = "user-id";
      name.textContent = user.user_id;
      const meta = document.createElement("span");
      meta.className = "user-meta";
      meta.textContent =
        countLabel(user.thread_count, "conversation", "conversations") +
        " · " +
        countLabel(user.message_count, "message", "messages");
      button.append(name, meta);
      button.addEventListener("click", function () {
        selectedUserId = user.user_id;
        selectedThreadKey = "";
        renderUsers();
        const first = user.threads[0];
        if (first) {
          openThread(first);
        }
      });
      userList.appendChild(button);
    });
  }

  async function openThread(thread) {
    selectedThreadKey = threadKey(thread);
    renderThreadShell(thread, true);
    try {
      const response = await fetch(
        "/api/v1/admin/threads/" + encodeURIComponent(thread.source) + "/" + encodeURIComponent(thread.id),
        { cache: "no-store" },
      );
      if (!response.ok) {
        throw new Error("thread failed");
      }
      renderThreadShell(thread, false, await response.json());
    } catch (_error) {
      renderEmpty("Could not load this conversation.");
    }
  }

  function renderThreadShell(activeThread, loading, detail) {
    const user = currentUser();
    transcript.replaceChildren();
    if (!user) {
      renderEmpty("Select a user ID to read the conversation.");
      return;
    }

    const switcher = document.createElement("div");
    switcher.className = "thread-switch";
    user.threads.forEach((thread) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "thread-button" + (threadKey(thread) === threadKey(activeThread) ? " is-active" : "");
      const title = document.createElement("span");
      title.className = "thread-title";
      title.textContent = threadLabel(thread);
      const meta = document.createElement("span");
      meta.className = "thread-meta";
      meta.textContent =
        countLabel(thread.message_count, "message", "messages") + " · " + formatTime(thread.updated_at);
      button.append(title, meta);
      button.addEventListener("click", function () {
        openThread(thread);
      });
      switcher.appendChild(button);
    });
    transcript.appendChild(switcher);

    if (loading) {
      transcript.appendChild(note("Loading this conversation…"));
      return;
    }
    const messages = detail && Array.isArray(detail.messages) ? detail.messages : [];
    if (!messages.length) {
      transcript.appendChild(note("This conversation has no messages yet."));
      return;
    }
    const list = document.createElement("div");
    list.className = "message-list";
    messages.forEach((message) => list.appendChild(renderMessage(message)));
    transcript.appendChild(list);
  }

  function renderMessage(message) {
    const article = document.createElement("article");
    const role = message.role === "user" ? "user" : "assistant";
    article.className = "message message-" + role;
    const label = document.createElement("span");
    label.className = "message-role";
    label.textContent = role === "user" ? "User" : "Assistant";
    const body = document.createElement("p");
    body.textContent = message.content || "";
    article.append(label, body);

    const metaBits = [message.status, message.reason, message.layer, formatTime(message.created_at)].filter(Boolean);
    if (metaBits.length) {
      const meta = document.createElement("p");
      meta.className = "message-meta";
      meta.textContent = metaBits.join(" · ");
      article.appendChild(meta);
    }

    const citations = Array.isArray(message.citations) ? message.citations : [];
    if (citations.length) {
      const list = document.createElement("ul");
      list.className = "citation-list";
      citations.forEach((citation) => {
        const item = document.createElement("li");
        const title = citation && citation.title ? citation.title : "Source";
        const location = citation && citation.location ? citation.location : "";
        item.textContent = location ? title + " — " + location : title;
        list.appendChild(item);
      });
      article.appendChild(list);
    }
    return article;
  }

  function renderEmpty(text) {
    transcript.replaceChildren(note(text));
  }

  function note(text) {
    const paragraph = document.createElement("p");
    paragraph.className = "empty-note";
    paragraph.textContent = text;
    return paragraph;
  }

  function threadKey(thread) {
    return thread.source + ":" + thread.id;
  }

  function threadLabel(thread) {
    if (thread.source === "study") {
      return "/" + thread.entry_path + " · " + thread.condition_id;
    }
    return "Home · " + (thread.title || "Untitled conversation");
  }

  function formatTime(value) {
    if (!value) {
      return "";
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return "";
    }
    return new Intl.DateTimeFormat("en", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  }

  function setStatus(text, isError) {
    statusNode.textContent = text;
    statusNode.classList.toggle("is-error", Boolean(isError));
  }
})();
