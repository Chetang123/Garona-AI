const chatArea = document.getElementById("chatArea");
const messages = document.getElementById("messages");
const welcome = document.getElementById("welcome");
const form = document.getElementById("chatForm");
const input = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const voiceBtn = document.getElementById("voiceBtn");

function addMessage(role, content) {
  welcome.style.display = "none";
  const row = document.createElement("div");
  row.className = `message ${role}`;
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "user" ? "You" : "G";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = content;
  row.append(avatar, bubble);
  messages.appendChild(row);
  chatArea.scrollTop = chatArea.scrollHeight;
  return bubble;
}

async function loadHistory() {
  try {
    const response = await fetch("/api/history");
    const history = await response.json();
    if (history.length) history.forEach(item => addMessage(item.role, item.content));
  } catch (error) {
    console.error("Could not load chat history", error);
  }
}

async function sendMessage(text) {
  const message = text.trim();
  if (!message) return;
  addMessage("user", message);
  input.value = "";
  input.style.height = "auto";
  sendBtn.disabled = true;
  const waiting = addMessage("assistant", "Thinking…");

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({message})
    });
    const data = await response.json();
    waiting.textContent = response.ok ? data.reply : (data.error || "Something went wrong.");
  } catch (error) {
    waiting.textContent = "Could not connect to the server. Please check that Flask is running.";
  } finally {
    sendBtn.disabled = false;
    input.focus();
    chatArea.scrollTop = chatArea.scrollHeight;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  sendMessage(input.value);
});
input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 150) + "px";
});
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});
document.querySelectorAll(".suggestion").forEach(button => {
  button.addEventListener("click", () => sendMessage(button.dataset.prompt));
});

document.getElementById("newChat").addEventListener("click", async () => {
  await fetch("/api/clear", {method: "POST"});
  messages.innerHTML = "";
  welcome.style.display = "block";
});

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
  const recognition = new SpeechRecognition();
  recognition.lang = "en-IN";
  recognition.interimResults = false;
  recognition.onstart = () => voiceBtn.classList.add("listening");
  recognition.onend = () => voiceBtn.classList.remove("listening");
  recognition.onresult = event => {
    input.value = (input.value + " " + event.results[0][0].transcript).trim();
    input.dispatchEvent(new Event("input"));
    input.focus();
  };
  recognition.onerror = () => {
    voiceBtn.title = "Voice recognition error. Try again.";
    voiceBtn.classList.remove("listening");
  };
  voiceBtn.addEventListener("click", () => recognition.start());
} else {
  voiceBtn.addEventListener("click", () => alert("Voice input works in supported browsers such as Chrome. You can still type your message."));
  voiceBtn.title = "Voice input is not supported in this browser";
}

loadHistory();
