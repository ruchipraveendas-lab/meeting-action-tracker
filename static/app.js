function showToast(message) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => {
    toast.classList.remove("show");
  }, 2400);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(label || "Copied");
  } catch (err) {
    const input = document.createElement("textarea");
    input.value = text;
    document.body.appendChild(input);
    input.select();
    document.execCommand("copy");
    document.body.removeChild(input);
    showToast(label || "Copied");
  }
}

document.addEventListener("click", async (event) => {
  const copyBtn = event.target.closest("[data-copy]");
  if (copyBtn) {
    copyText(copyBtn.dataset.copy, copyBtn.dataset.label);
    return;
  }

  const deleteBtn = event.target.closest("[data-delete-action]");
  if (deleteBtn) {
    const actionId = deleteBtn.dataset.deleteAction;
    if (!confirm("Delete this action item?")) return;
    const res = await fetch(`/actions/${actionId}`, { method: "DELETE" });
    if (res.ok) {
      window.location.reload();
    } else {
      showToast("Failed to delete action");
    }
    return;
  }

  const statusBtn = event.target.closest("[data-mark-status]");
  if (statusBtn) {
    const actionId = statusBtn.dataset.markStatus;
    const status = statusBtn.dataset.status;
    const res = await fetch(`/actions/${actionId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (res.ok) {
      window.location.reload();
    } else {
      showToast("Failed to update status");
    }
    return;
  }

  const editBtn = event.target.closest("[data-edit-action]");
  if (editBtn) {
    openActionModal(editBtn.dataset);
    return;
  }
});

const modal = document.getElementById("action-modal");
const openAddBtn = document.getElementById("btn-open-add-action");
const closeModalBtn = document.getElementById("btn-close-modal");
const actionForm = document.getElementById("action-form");

function openActionModal(data) {
  if (!modal) return;
  const isEdit = Boolean(data && data.editAction);
  document.getElementById("modal-title").textContent = isEdit ? "Edit Action Item" : "Add Action Item";
  document.getElementById("edit-action-id").value = isEdit ? data.editAction : "";
  document.getElementById("m-title").value = isEdit ? data.title : "";
  document.getElementById("m-owner").value = isEdit ? data.owner : "";
  document.getElementById("m-due").value = isEdit ? data.due : "";
  document.getElementById("m-priority").value = isEdit ? data.priority : "medium";
  document.getElementById("m-status").value = isEdit ? data.status : "pending_confirmation";
  document.getElementById("m-reset").checked = false;
  document.getElementById("m-status-wrap").style.display = isEdit ? "flex" : "none";
  document.getElementById("m-reset-wrap").style.display = isEdit ? "flex" : "none";
  modal.classList.add("open");
}

function closeActionModal() {
  if (modal) modal.classList.remove("open");
}

if (openAddBtn) openAddBtn.addEventListener("click", () => openActionModal(null));
if (closeModalBtn) closeModalBtn.addEventListener("click", closeActionModal);
if (modal) {
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeActionModal();
  });
}

if (actionForm) {
  actionForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const meetingId = actionForm.dataset.meetingId;
    const editId = document.getElementById("edit-action-id").value;
    const payload = {
      title: document.getElementById("m-title").value.trim(),
      owner_name: document.getElementById("m-owner").value.trim() || "Unassigned",
      due_date: document.getElementById("m-due").value,
      priority: document.getElementById("m-priority").value,
    };

    let url = `/meetings/${meetingId}/actions`;
    let method = "POST";
    if (editId) {
      url = `/actions/${editId}`;
      method = "PUT";
      payload.status = document.getElementById("m-status").value;
      payload.reset_confirmation = document.getElementById("m-reset").checked;
    }

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (res.ok) {
      window.location.reload();
    } else {
      const err = await res.json().catch(() => ({}));
      showToast(err.error || "Could not save action item");
    }
  });
}

const saveTranscriptBtn = document.getElementById("btn-save-transcript");
if (saveTranscriptBtn) {
  saveTranscriptBtn.addEventListener("click", async () => {
    const meetingId = saveTranscriptBtn.dataset.meetingId;
    const transcript = document.getElementById("detail-transcript").value;
    const notes = document.getElementById("detail-notes").value;
    const res = await fetch(`/meetings/${meetingId}/transcript`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, notes }),
    });
    if (res.ok) {
      showToast("Notes saved");
    } else {
      showToast("Failed to save notes");
    }
  });
}

const extractBtn = document.getElementById("btn-extract-actions");
if (extractBtn) {
  extractBtn.addEventListener("click", async () => {
    const meetingId = extractBtn.dataset.meetingId;
    const transcript = document.getElementById("detail-transcript").value;
    const res = await fetch(`/meetings/${meetingId}/extract`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
      showToast(`Added ${data.added} new action item(s)`);
      setTimeout(() => window.location.reload(), 500);
    } else {
      showToast(data.error || "Extraction failed");
    }
  });
}

const sendConfirmBtn = document.getElementById("btn-send-confirmations");
if (sendConfirmBtn) {
  sendConfirmBtn.addEventListener("click", async () => {
    const meetingId = sendConfirmBtn.dataset.meetingId;
    sendConfirmBtn.disabled = true;
    const res = await fetch(`/meetings/${meetingId}/send-confirmations`, { method: "POST" });
    const data = await res.json().catch(() => ({}));
    sendConfirmBtn.disabled = false;
    if (res.ok) {
      showToast(`Emails sent: ${data.sent}, failed/skipped: ${data.failed}`);
      setTimeout(() => window.location.reload(), 700);
    } else {
      showToast(data.error || "Could not send emails");
    }
  });
}

const remindersBtn = document.getElementById("btn-send-reminders");
if (remindersBtn) {
  remindersBtn.addEventListener("click", async () => {
    remindersBtn.disabled = true;
    const res = await fetch("/reminders/send-overdue", { method: "POST" });
    const data = await res.json().catch(() => ({}));
    remindersBtn.disabled = false;
    if (res.ok) {
      showToast(`Overdue reminders sent: ${data.sent}, failed/skipped: ${data.failed}`);
      setTimeout(() => window.location.reload(), 700);
    } else {
      showToast(data.error || "Could not send reminders");
    }
  });
}
