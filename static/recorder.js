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
    document.getElementById("title").value = "Sprint Review & Webhook Rollout (Hinglish)";
    document.getElementById("organizer").value = "Ananya Gupta";
    document.getElementById("participants").value = "Rahul Sharma, Priya Nair, Sneha Rao, Aman Verma";
    document.getElementById("notes").value = "Quick English + Hinglish sample call with decisions and timestamps.";
    transcriptBox.value = [
      "[00:10] Ananya: Chalo sprint review start karte hain.",
      "[01:22] Ananya: Humne decide kiya ki Friday tak naya webhook flow rollout karenge.",
      "[02:04] Rahul Sharma ko payment webhook ke edge-case tests likhne hain by 2026-12-23.",
      "[03:18] Sneha Rao ko invoice PDF ka updated font spec bhejna hai tomorrow.",
      "[03:56] Aman Verma will update the staging environment variables today because it is urgent."
    ].join("\n");
    showToast("Example transcript loaded");
  });
}

meetingForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideError();

  const saveBtn = document.getElementById("btn-save-meeting");
  saveBtn.disabled = true;
  saveBtn.textContent = "Processing...";

  const formData = new FormData();
  formData.append("title", document.getElementById("title").value.trim());
  formData.append("meeting_date", document.getElementById("meeting_date").value);
  formData.append("organizer", document.getElementById("organizer").value.trim());
  formData.append("participants", document.getElementById("participants").value.trim());
  formData.append("language", document.getElementById("language").value);
  formData.append("transcript", transcriptBox.value.trim());
  formData.append("notes", document.getElementById("notes").value.trim());
  formData.append("duration_seconds", String(secondsElapsed));
  formData.append("auto_extract", document.getElementById("auto_extract").checked ? "true" : "false");
  formData.append("send_emails", document.getElementById("send_emails").checked ? "true" : "false");

  const transcriptInput = document.getElementById("transcript_upload");
  if (transcriptInput && transcriptInput.files.length > 0) {
    formData.append("transcript_file", transcriptInput.files[0]);
  }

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
      saveBtn.textContent = "Process Meeting & Extract Actions";
      return;
    }
    window.location.href = data.redirect_url;
  } catch (err) {
    showError("Network error while saving meeting.");
    saveBtn.disabled = false;
    saveBtn.textContent = "Process Meeting & Extract Actions";
  }
});
