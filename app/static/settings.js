(() => {
  "use strict";

  const form = document.getElementById("settings-form");
  const status = document.getElementById("settings-status");
  const saveBtn = document.getElementById("save-btn");

  function setStatus(message, isError) {
    status.textContent = message;
    status.classList.toggle("is-error", Boolean(isError));
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    setStatus("");
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving…";

    const conditions = [...form.querySelectorAll("[data-entry-path]")].map((card) => ({
      entry_path: card.dataset.entryPath,
      persona: card.querySelector(".persona").value,
      rag_enabled: card.querySelector(".rag-enabled").checked,
    }));

    try {
      const response = await fetch("/api/v1/settings/conditions", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          shared_rules: document.getElementById("shared-rules").value,
          shared_rules_without_rag: document.getElementById("shared-rules-off").value,
          conditions,
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = payload.detail;
        setStatus(typeof detail === "string" ? detail : "Could not save", true);
        return;
      }
      setStatus("Saved. The next turn uses the new prompt and RAG switch.");
    } catch {
      setStatus("Network error. Nothing was saved.", true);
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save";
    }
  });
})();
