let mediaRecorder = null;
let audioChunks = [];
let recordedBlob = null;
let mediaStream = null;
let recognition = null;
let timerInterval = null;
let secondsElapsed = 0;

const startBtn = document.getElementById("btn-start-rec");
const stopBtn = document.getElementById("btn-stop-rec");
const clearBtn = document.getElementById("btn-clear-rec");
const recDot = document.getElementById("rec-dot");
const recLabel = document.getElementById("rec-label");
const recTimer = document.getElementById("rec-timer");
const recPreview = document.getElementById("rec-preview");
const speechHint = document.getElementById("speech-hint");
const transcriptBox = document.getElementById("transcript");
const meetingForm = document.getElementById("meeting-form");
const sampleBtn = document.getElementById("btn-load-sample");
const errorBox = document.getElementById("form-error");

function formatTime(totalSeconds) {
  const mins = String(Math.floor(totalSeconds / 60)).padStart(2, "0");
  const secs = String(totalSeconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

function showError(message) {
  errorBox.textContent = message;
  errorBox.style.display = "block";
}

function hideError() {
  errorBox.style.display = "none";
}

function startSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    speechHint.textContent = "Audio recording works here. Live speech-to-text is not supported in this browser, so paste or type the transcript below after recording.";
    return;
  }

  recognition = new SpeechRecognition();
  recognition.lang = "en-US";
  recognition.continuous = true;
  recognition.interimResults = false;

  recognition.onresult = (event) => {
    let text = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) {
        text += event.results[i][0].transcript.trim() + " ";
      }
    }
    if (text.trim()) {
      const current = transcriptBox.value.trim();
      transcriptBox.value = current ? `${current} ${text.trim()}` : text.trim();
    }
  };

  recognition.onerror = () => {
    speechHint.textContent = "Live transcript paused. Audio recording is still active.";
  };

  recognition.onend = () => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      try {
        recognition.start();
      } catch (_err) {}
    }
  };

  try {
    recognition.start();
    speechHint.textContent = "Live speech-to-text is active. Speak clearly for accurate task extraction.";
  } catch (_err) {}
}

function stopSpeechRecognition() {
  if (recognition) {
    try {
      recognition.stop();
    } catch (_err) {}
    recognition = null;
  }
}

startBtn.addEventListener("click", async () => {
  hideError();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showError("Microphone access is not available in this browser.");
    return;
  }

  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (err) {
    showError("Could not access microphone. Please allow mic permission or upload an audio file.");
    return;
  }

  audioChunks = [];
  recordedBlob = null;
  secondsElapsed = 0;
  recTimer.textContent = "00:00";

  mediaRecorder = new MediaRecorder(mediaStream);
  mediaRecorder.ondataavailable = (event) => {
    if (event.data.size > 0) audioChunks.push(event.data);
  };

  mediaRecorder.onstop = () => {
    const mime = mediaRecorder.mimeType || "audio/webm";
    recordedBlob = new Blob(audioChunks, { type: mime });
    const url = URL.createObjectURL(recordedBlob);
    recPreview.src = url;
    recPreview.style.display = "block";
    clearBtn.disabled = false;
    recLabel.textContent = "Recording ready";
    recDot.classList.remove("live");
    if (mediaStream) {
      mediaStream.getTracks().forEach((track) => track.stop());
    }
  };

  mediaRecorder.start();
  startSpeechRecognition();

  timerInterval = setInterval(() => {
    secondsElapsed += 1;
    recTimer.textContent = formatTime(secondsElapsed);
  }, 1000);

  recDot.classList.add("live");
  recLabel.textContent = "Recording...";
  startBtn.disabled = true;
  stopBtn.disabled = false;
  clearBtn.disabled = true;
});

stopBtn.addEventListener("click", () => {
  clearInterval(timerInterval);
  stopSpeechRecognition();
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
  }
  startBtn.disabled = false;
  stopBtn.disabled = true;
});

clearBtn.addEventListener("click", () => {
  recordedBlob = null;
  audioChunks = [];
  secondsElapsed = 0;
  recTimer.textContent = "00:00";
  recPreview.style.display = "none";
  recPreview.src = "";
  recLabel.textContent = "Ready to record";
  clearBtn.disabled = true;
});

document.querySelectorAll("[data-add-participant]").forEach((chip) => {
  chip.addEventListener("click", () => {
    const input = document.getElementById("participants");
    const name = chip.dataset.addParticipant;
    const list = input.value.split(",").map((s) => s.trim()).filter(Boolean);
    if (!list.includes(name)) {
      list.push(name);
      input.value = list.join(", ");
    }
  });
});

if (sampleBtn) {
  sampleBtn.addEventListener("click", () => {
    document.getElementById("title").value = "Weekly Sprint Planning";
    document.getElementById("organizer").value = "Ananya";
    document.getElementById("participants").value = "Rahul, Priya, Aman";
    document.getElementById("notes").value = "Discussed login flow fixes, QA checklist, and staging deployment timeline.";
    transcriptBox.value = [
      "Welcome everyone to the sprint planning call.",
      "Rahul will fix the login timeout bug by Friday.",
      "Priya needs to prepare the QA test checklist by tomorrow.",
      "Action: Aman to deploy the staging build today because it is urgent.",
      "Can we move the demo slot to next week?",
      "Ananya should share the final release summary with the team by Monday."
    ].join("\n");
    showToast("Example transcript loaded");
  });
}

meetingForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideError();

  const saveBtn = document.getElementById("btn-save-meeting");
  saveBtn.disabled = true;
  saveBtn.textContent = "Saving...";

  const formData = new FormData();
  formData.append("title", document.getElementById("title").value.trim());
  formData.append("meeting_date", document.getElementById("meeting_date").value);
  formData.append("organizer", document.getElementById("organizer").value.trim());
  formData.append("participants", document.getElementById("participants").value.trim());
  formData.append("transcript", transcriptBox.value.trim());
  formData.append("notes", document.getElementById("notes").value.trim());
  formData.append("duration_seconds", String(secondsElapsed));
  formData.append("auto_extract", document.getElementById("auto_extract").checked ? "true" : "false");

  const uploadInput = document.getElementById("audio_upload");
  if (uploadInput.files.length > 0) {
    formData.append("audio", uploadInput.files[0]);
  } else if (recordedBlob) {
    formData.append("audio", recordedBlob, "meeting-recording.webm");
  }

  try {
    const res = await fetch("/meetings", { method: "POST", body: formData });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showError(data.error || "Could not save meeting.");
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Meeting & Extract Actions";
      return;
    }
    window.location.href = data.redirect_url;
  } catch (err) {
    showError("Network error while saving meeting.");
    saveBtn.disabled = false;
    saveBtn.textContent = "Save Meeting & Extract Actions";
  }
});
