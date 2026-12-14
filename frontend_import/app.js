const messages = document.getElementById("messages");
const welcome = document.getElementById("welcome");
const form = document.getElementById("chatForm");
const input = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const voiceBtn = document.getElementById("voiceBtn");
const voiceModeBtn = document.getElementById("voiceModeBtn");
const voiceStatus = document.getElementById("voiceStatus");
const creditsDisplay = document.getElementById("creditsDisplay");
const conversationList = document.getElementById("conversationList");
const newChatBtn = document.getElementById("newChat");
const mobileMenu = document.getElementById("mobileMenu");
const sidebar = document.getElementById("sidebar");

let currentConversationId = null;
let voiceMode = false;
let isSending = false;
let recognition = null;

function showWelcome(show) {
    welcome.style.display = show ? "block" : "none";
}

function addMessage(role, content, audioUrl = null) {
    showWelcome(false);

    const row = document.createElement("div");
    row.className = `message ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = role === "assistant" ? "G" : "You";

    const bubble = document.createElement("div");
    bubble.className = "message-content";
    bubble.textContent = content;

    if (audioUrl) {
        const audio = document.createElement("audio");
        audio.controls = true;
        audio.preload = "none";
        audio.src = audioUrl;
        bubble.appendChild(document.createElement("br"));
        bubble.appendChild(audio);

        audio.play().catch(() => {
            // The user can press play if automatic playback is blocked.
        });
    }

    if (role === "user") {
        row.appendChild(bubble);
        row.appendChild(avatar);
    } else {
        row.appendChild(avatar);
        row.appendChild(bubble);
    }

    messages.appendChild(row);
    document.getElementById("chatArea").scrollTop =
        document.getElementById("chatArea").scrollHeight;

    return row;
}

function showWaiting() {
    const row = addMessage("assistant", "GARONA AI is thinking...");
    row.classList.add("waiting-message");
    return row;
}

function updateCredits(credits) {
    if (credits !== undefined && credits !== null) {
        creditsDisplay.textContent = `${credits} credits left`;
    }
}

function showError(message) {
    addMessage("assistant", message);
}

async function loadConversations() {
    try {
        const response = await fetch("/api/conversations");
        if (response.status === 401) {
            window.location.href = "/";
            return;
        }

        const data = await response.json();
        const conversations = data.conversations || [];

        conversationList.innerHTML = "";

        if (conversations.length === 0) {
            const empty = document.createElement("p");
            empty.className = "history-empty";
            empty.textContent = "Your conversations will appear here.";
            conversationList.appendChild(empty);
            return;
        }

        conversations.forEach(conversation => {
            const button = document.createElement("button");
            button.className = "conversation-item";
            button.textContent = conversation.title || "New conversation";
            button.title = conversation.title || "New conversation";

            if (String(conversation.id) === String(currentConversationId)) {
                button.classList.add("active");
            }

            button.addEventListener("click", () => {
                openConversation(conversation.id);
            });

            conversationList.appendChild(button);
        });
    } catch (error) {
        console.error("Could not load conversations:", error);
    }
}

async function openConversation(id) {
    try {
        const response = await fetch(`/api/conversations/${id}`);

        if (response.status === 401) {
            window.location.href = "/";
            return;
        }

        const data = await response.json();

        if (!response.ok) {
            showError(data.error || "Could not open this conversation.");
            return;
        }

        currentConversationId = data.conversation.id;
        messages.innerHTML = "";

        (data.messages || []).forEach(message => {
            addMessage(message.role, message.content);
        });

        showWelcome(messages.children.length === 0);
        await loadConversations();

        sidebar.classList.remove("open");
    } catch (error) {
        console.error(error);
        showError("Could not load this conversation. Please try again.");
    }
}

function startNewChat() {
    currentConversationId = null;
    messages.innerHTML = "";
    showWelcome(true);
    loadConversations();
    input.focus();
    sidebar.classList.remove("open");
}

async function sendMessage(text) {
    if (!text || isSending) return;

    isSending = true;
    sendBtn.disabled = true;
    input.disabled = true;

    addMessage("user", text);

    const waiting = showWaiting();

    try {
        const endpoint = voiceMode ? "/ask_voice" : "/ask";

        const payload = voiceMode
            ? { question: text }
            : {
                question: text,
                conversation_id: currentConversationId
            };

        const response = await fetch(endpoint, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        const data = await response.json();
        waiting.remove();

        if (data.login_required || response.status === 401) {
            window.location.href = "/";
            return;
        }

        if (data.credit_finished) {
            updateCredits(0);
            showError("You have used all your free credits. Please visit the upgrade page to continue.");
            const link = document.createElement("a");
            link.href = "/upgrade";
            link.textContent = "Upgrade your account";
            link.style.color = "#75aaff";
            messages.lastElementChild.querySelector(".message-content").appendChild(
                document.createElement("br")
            );
            messages.lastElementChild.querySelector(".message-content").appendChild(link);
            return;
        }

        if (!response.ok || data.error) {
            showError(data.error || "Something went wrong. Please try again.");
            return;
        }

        if (!data.answer) {
            showError("GARONA AI returned an empty response. Please try again.");
            return;
        }

        if (data.conversation_id) {
            currentConversationId = data.conversation_id;
        }

        updateCredits(data.credits);

        addMessage(
            "assistant",
            data.answer,
            data.audio_url || null
        );

        if (!voiceMode) {
            await loadConversations();
        }

    } catch (error) {
        waiting.remove();
        console.error("Message error:", error);
        showError("Connection error. Please check your internet connection and try again.");
    } finally {
        isSending = false;
        sendBtn.disabled = false;
        input.disabled = false;
        input.focus();
    }
}

form.addEventListener("submit", event => {
    event.preventDefault();

    const text = input.value.trim();
    if (!text) return;

    input.value = "";
    input.style.height = "auto";

    sendMessage(text);
});

input.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        form.requestSubmit();
    }
});

input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 150)}px`;
});

newChatBtn.addEventListener("click", startNewChat);

voiceModeBtn.addEventListener("click", () => {
    voiceMode = !voiceMode;
    voiceModeBtn.classList.toggle("active", voiceMode);
    voiceModeBtn.setAttribute("aria-pressed", String(voiceMode));
    voiceStatus.textContent = voiceMode
        ? "Voice replies enabled. GARONA AI will speak its answers."
        : "Text mode enabled.";
});

document.querySelectorAll(".suggestion").forEach(button => {
    button.addEventListener("click", () => {
        const prompt = button.dataset.prompt;
        input.value = prompt;
        form.requestSubmit();
    });
});

// Browser speech recognition: converts your speech into text.
const SpeechRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;

if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    recognition.continuous = false;
    recognition.interimResults = false;

    recognition.onstart = () => {
        voiceBtn.classList.add("active");
        voiceStatus.textContent = "Listening... Speak now.";
    };

    recognition.onresult = event => {
        const transcript = event.results[0][0].transcript;
        input.value = transcript;
        input.focus();
        input.dispatchEvent(new Event("input"));
        voiceStatus.textContent = "Speech converted to text. Press send when ready.";
    };

    recognition.onerror = event => {
        voiceStatus.textContent =
            event.error === "not-allowed"
                ? "Microphone permission was denied."
                : "Could not recognise speech. Please try again.";
    };

    recognition.onend = () => {
        voiceBtn.classList.remove("active");
    };

    voiceBtn.addEventListener("click", () => {
        try {
            recognition.start();
        } catch (error) {
            voiceStatus.textContent = "Microphone is already listening.";
        }
    });
} else {
    voiceBtn.disabled = true;
    voiceBtn.title = "Speech recognition is not supported in this browser.";
    voiceStatus.textContent = "Voice input may not be supported in this browser.";
}

mobileMenu.addEventListener("click", () => {
    sidebar.classList.toggle("open");
});

document.addEventListener("click", event => {
    if (
        window.innerWidth <= 700 &&
        sidebar.classList.contains("open") &&
        !sidebar.contains(event.target) &&
        !mobileMenu.contains(event.target)
    ) {
        sidebar.classList.remove("open");
    }
});

// Load saved conversations when the chat page opens.
loadConversations();
