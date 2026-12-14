const messages = document.getElementById("messages");
const welcome = document.getElementById("welcome");
const form = document.getElementById("chatForm");
const input = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const voiceBtn = document.getElementById("voiceBtn");
const voiceStatus = document.getElementById("voiceStatus");
const conversationList = document.getElementById("conversationList");
const newChatBtn = document.getElementById("newChat");
const mobileMenu = document.getElementById("mobileMenu");
const sidebar = document.getElementById("sidebar");
const chatArea = document.getElementById("chatArea");

const attachmentBtn = document.getElementById("attachmentBtn");
const attachmentMenu = document.getElementById("attachmentMenu");
const uploadFileBtn = document.getElementById("uploadFileBtn");
const uploadImageBtn = document.getElementById("uploadImageBtn");
const fileInput = document.getElementById("fileInput");
const imageInput = document.getElementById("imageInput");

let currentConversationId = null;
let isSending = false;
let recognition = null;
let activeRequestController = null;

function showWelcome(show) {
    welcome.style.display = show ? "block" : "none";
}

function scrollToBottom() {
    chatArea.scrollTop = chatArea.scrollHeight;
}

function addMessage(role, content, sources = []) {
    showWelcome(false);

    const row = document.createElement("div");
    row.className = `message ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.textContent = role === "assistant" ? "G" : "You";

    const bubble = document.createElement("div");
    bubble.className = "message-content";
    if (role === "assistant" && content) {
        const renderedHTML = marked.parse(content, {
            gfm: true,
            breaks: true
        });

        bubble.innerHTML = DOMPurify.sanitize(renderedHTML);

        if (typeof renderMathInElement === "function") {
            renderMathInElement(bubble, {
                delimiters: [
                    { left: "$$", right: "$$", display: true },
                    { left: "\\[", right: "\\]", display: true },
                    { left: "\\(", right: "\\)", display: false },
                    { left: "$", right: "$", display: false }
                ],
                throwOnError: false
            });
        }
    } else {
        bubble.textContent = content;
    }

    if (role === "assistant" && Array.isArray(sources) && sources.length > 0) {
        const sourceSection = document.createElement("div");
        sourceSection.className = "answer-sources";

        const heading = document.createElement("strong");
        heading.textContent = "Sources";
        sourceSection.appendChild(heading);

        const sourceList = document.createElement("ul");

        sources.forEach(source => {
            if (!source || typeof source.title !== "string" ||
                typeof source.url !== "string") return;

            try {
                const url = new URL(source.url);
                if (!["http:", "https:"].includes(url.protocol)) return;

                const item = document.createElement("li");
                const link = document.createElement("a");

                link.href = url.href;
                link.textContent = source.title;
                link.target = "_blank";
                link.rel = "noopener noreferrer";

                item.appendChild(link);
                sourceList.appendChild(item);
            } catch {
                return;
            }
        });

        if (sourceList.children.length > 0) {
            sourceSection.appendChild(sourceList);
            bubble.appendChild(sourceSection);
        }
    }

    if (role === "user") {
        row.appendChild(bubble);
        row.appendChild(avatar);
    } else {
        row.appendChild(avatar);
        row.appendChild(bubble);
    }

    messages.appendChild(row);
    scrollToBottom();

    return row;
}

function showWaiting() {
    const row = addMessage("assistant", "");
    const dots = document.createElement("div");
    dots.className = "thinking-dots";
    dots.innerHTML = "<span></span><span></span><span></span>";
    row.querySelector(".message-content").appendChild(dots);
    row.classList.add("waiting-message");
    return row;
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
    input.value = "";
    input.style.height = "auto";
    input.focus();
    sidebar.classList.remove("open");
}

async function sendMessage(text) {
    if (!text || isSending) return;

    isSending = true;
    activeRequestController = new AbortController();
    form.classList.add("is-sending");
    sendBtn.textContent = "■";
    sendBtn.disabled = false;
    input.disabled = true;

    addMessage("user", text);

    const waiting = showWaiting();

    try {
        const response = await fetch("/ask", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                question: text,
                conversation_id: currentConversationId
            }),
            signal: activeRequestController.signal
        });

        const data = await response.json();
        waiting.remove();

        if (data.login_required || response.status === 401) {
            window.location.href = "/";
            return;
        }

        if (data.daily_limit_reached || response.status === 429) {
            showError("Today's usage limit has been reached. Please try again tomorrow.");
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

        addMessage("assistant", data.answer);

        await loadConversations();

    } catch (error) {
        waiting.remove();
        if (error.name === "AbortError") {
            console.log("Generation stopped by user.");
        } else {
            console.error("Message error:", error);
            showError("Connection error. Please check your internet connection and try again.");
        }
    } finally {
        isSending = false;
        activeRequestController = null;
        form.classList.remove("is-sending");
        sendBtn.textContent = "↑";
        input.disabled = false;
        updateComposerState();
        input.focus();
    }
}

sendBtn.addEventListener("click", event => {
    if (isSending) {
        event.preventDefault();
        activeRequestController?.abort();
    }
});

function updateComposerState() {
    form.classList.toggle("has-text", input.value.trim().length > 0);
}

form.addEventListener("submit", event => {
    event.preventDefault();

    const text = input.value.trim();
    if (!text || isSending) return;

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
    updateComposerState();
});

updateComposerState();

newChatBtn.addEventListener("click", startNewChat);

document.querySelectorAll(".suggestion").forEach(button => {
    button.addEventListener("click", () => {
        input.value = button.dataset.prompt;
        form.requestSubmit();
    });
});

/* ATTACHMENT MENU */

attachmentBtn.addEventListener("click", event => {
    event.stopPropagation();
    attachmentMenu.classList.toggle("open");
});

attachmentMenu.addEventListener("click", event => {
    event.stopPropagation();
});

uploadFileBtn.addEventListener("click", () => {
    attachmentMenu.classList.remove("open");
    fileInput.click();
});

uploadImageBtn.addEventListener("click", () => {
    attachmentMenu.classList.remove("open");
    imageInput.click();
});

fileInput.addEventListener("change", () => {
    if (fileInput.files.length) {
        voiceStatus.textContent =
            `Selected: ${fileInput.files[0].name}. File uploads are coming later.`;
    }
});

imageInput.addEventListener("change", () => {
    if (imageInput.files.length) {
        voiceStatus.textContent =
            `Selected: ${imageInput.files[0].name}. Image uploads are coming later.`;
    }
});

document.addEventListener("click", () => {
    attachmentMenu.classList.remove("open");
});

/* SPEECH TO TEXT */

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
        input.value = event.results[0][0].transcript;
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
}

/* MOBILE SIDEBAR */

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

/* LOAD CONVERSATIONS */

loadConversations();
