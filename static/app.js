const messages = document.getElementById("messages");
const welcome = document.getElementById("welcome");
const form = document.getElementById("chatForm");
const input = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const voiceBtn = document.getElementById("voiceBtn");
const voiceModeBtn = document.getElementById("voiceModeBtn");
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
const cameraBtn = document.getElementById("cameraBtn");
const cameraInput = document.getElementById("cameraInput");
const fileInput = document.getElementById("fileInput");
const imageInput = document.getElementById("imageInput");

let currentConversationId = null;
let isSending = false;
let recognition = null;
let activeRequestController = null;
let selectedImageFile = null;
let imagePreviewUrl = null;
let selectedDocumentFile = null;

const imagePreview = document.createElement("div");
imagePreview.hidden = true;
imagePreview.className = "image-attachment-preview";

const documentPreview = document.createElement("div");
documentPreview.hidden = true;
documentPreview.className = "document-attachment-preview";

form.insertBefore(imagePreview, form.firstChild);
form.insertBefore(documentPreview, form.firstChild);

function clearSelectedDocument() {
    selectedDocumentFile = null;
    fileInput.value = "";
    documentPreview.replaceChildren();
    documentPreview.hidden = true;
}

function showSelectedDocument(file) {
    clearSelectedImage();
    clearSelectedDocument();

    selectedDocumentFile = file;

    const card = document.createElement("div");
    card.className = "document-preview-card";

    const icon = document.createElement("div");
    icon.className = "document-preview-icon";
    icon.textContent = file.name.toLowerCase().endsWith(".pdf") ? "PDF" :
        file.name.toLowerCase().endsWith(".docx") ? "DOCX" : "TXT";

    const info = document.createElement("div");
    info.className = "document-preview-info";

    const name = document.createElement("div");
    name.className = "document-preview-name";
    name.textContent = file.name;

    const size = document.createElement("div");
    size.className = "document-preview-size";
    size.textContent = file.size < 1024 * 1024
        ? `${(file.size / 1024).toFixed(1)} KB`
        : `${(file.size / (1024 * 1024)).toFixed(2)} MB`;

    info.append(name, size);

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "image-preview-action remove";
    remove.textContent = "Remove";
    remove.addEventListener("click", clearSelectedDocument);

    card.append(icon, info, remove);
    documentPreview.replaceChildren(card);
    documentPreview.hidden = false;
}

function clearSelectedImage() {
    selectedImageFile = null;
    imageInput.value = "";

    if (imagePreviewUrl) {
        URL.revokeObjectURL(imagePreviewUrl);
        imagePreviewUrl = null;
    }

    imagePreview.replaceChildren();
    imagePreview.hidden = true;
}

function showSelectedImage(file) {
    clearSelectedDocument();
    clearSelectedImage();
    selectedImageFile = file;
    imagePreviewUrl = URL.createObjectURL(file);

    const thumbnail = document.createElement("img");
    thumbnail.src = imagePreviewUrl;
    thumbnail.alt = "Attached image";
    thumbnail.className = "image-preview-thumbnail";

    const toolbar = document.createElement("div");
    toolbar.className = "image-preview-toolbar";

    function makeAction(label, action, extraClass = "") {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        button.className = `image-preview-action ${extraClass}`;
        button.addEventListener("click", action);
        return button;
    }

    toolbar.append(
        makeAction("Edit", () => openImageEditor()),
        makeAction("Resize", resizeSelectedImage),
        makeAction("Markup", () => openImageEditor(true)),
        makeAction("Remove", clearSelectedImage, "remove")
    );

    imagePreview.replaceChildren(thumbnail, toolbar);
    imagePreview.hidden = false;
}

async function resizeSelectedImage() {
    if (!selectedImageFile) return;

    const image = new Image();
    const sourceUrl = URL.createObjectURL(selectedImageFile);

    image.onload = () => {
        const defaultWidth = Math.min(image.naturalWidth, 1600);
        const answer = window.prompt(
            "Enter the new image width in pixels:",
            String(defaultWidth)
        );

        if (answer === null) {
            URL.revokeObjectURL(sourceUrl);
            return;
        }

        const newWidth = Math.round(Number(answer));

        if (!Number.isFinite(newWidth) || newWidth < 1 || newWidth > 10000) {
            voiceStatus.textContent = "Please enter a valid width.";
            URL.revokeObjectURL(sourceUrl);
            return;
        }

        const newHeight = Math.max(
            1, Math.round(image.naturalHeight * newWidth / image.naturalWidth)
        );

        const canvas = document.createElement("canvas");
        canvas.width = newWidth;
        canvas.height = newHeight;

        canvas.getContext("2d").drawImage(
            image, 0, 0, newWidth, newHeight
        );

        const mimeType = selectedImageFile.type || "image/png";

        canvas.toBlob(blob => {
            URL.revokeObjectURL(sourceUrl);

            if (!blob) {
                voiceStatus.textContent = "Could not resize the image.";
                return;
            }

            const resizedFile = new File(
                [blob],
                selectedImageFile.name,
                { type: blob.type || mimeType, lastModified: Date.now() }
            );

            showSelectedImage(resizedFile);
            voiceStatus.textContent = "Image resized and ready to send.";
        }, mimeType, 0.92);
    };

    image.onerror = () => {
        URL.revokeObjectURL(sourceUrl);
        voiceStatus.textContent = "Could not open the image for resizing.";
    };

    image.src = sourceUrl;
}

function showWelcome(show) {
    welcome.style.display = show ? "block" : "none";
}

function scrollToBottom() {
    chatArea.scrollTop = chatArea.scrollHeight;
}

function addMessage(role, content, sources = [], imageFile = null, documentFile = null) {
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
        if (imageFile || documentFile) {
            const stack = document.createElement("div");
            stack.className = "user-message-stack";

            if (imageFile) {
                const image = document.createElement("img");
                const imageUrl = URL.createObjectURL(imageFile);

                image.src = imageUrl;
                image.alt = "Uploaded image";
                image.className = "sent-message-image";

                image.addEventListener("load", () => {
                    URL.revokeObjectURL(imageUrl);
                }, { once: true });

                image.addEventListener("error", () => {
                    URL.revokeObjectURL(imageUrl);
                }, { once: true });

                stack.appendChild(image);
            }

            if (documentFile) {
                const fileCard = document.createElement("div");
                fileCard.className = "sent-document-card";

                const fileName = document.createElement("div");
                fileName.className = "sent-document-name";
                fileName.textContent = documentFile.name;

                const fileSize = document.createElement("div");
                fileSize.className = "sent-document-size";
                fileSize.textContent = documentFile.size < 1024 * 1024
                    ? `${(documentFile.size / 1024).toFixed(1)} KB`
                    : `${(documentFile.size / (1024 * 1024)).toFixed(2)} MB`;

                fileCard.append(fileName, fileSize);
                stack.appendChild(fileCard);
            }

            stack.appendChild(bubble);
            row.appendChild(stack);
        } else {
            row.appendChild(bubble);
        }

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
    clearSelectedImage();
    clearSelectedDocument();
    input.value = "";
    input.style.height = "auto";
    input.focus();
    sidebar.classList.remove("open");
}

async function sendMessage(text) {
    if ((!text && !selectedImageFile && !selectedDocumentFile) || isSending) return;

    const imageFileToSend = selectedImageFile;
    const documentFileToSend = selectedDocumentFile;

    if (imageFileToSend) clearSelectedImage();
    if (documentFileToSend) clearSelectedDocument();

    const messageText = text || (
        imageFileToSend
            ? "Please analyse this image and explain what it contains."
            : documentFileToSend
                ? "Please read the attached document and summarize its contents."
                : ""
    );

    isSending = true;
    activeRequestController = new AbortController();
    form.classList.add("is-sending");
    sendBtn.textContent = "■";
    sendBtn.disabled = false;
    input.disabled = true;

    addMessage("user", messageText, [], imageFileToSend, documentFileToSend);

    const waiting = showWaiting();

    try {
        let requestOptions;

        if (imageFileToSend || documentFileToSend) {
            const formData = new FormData();
            formData.append("question", messageText);

            if (imageFileToSend) {
                formData.append("image", imageFileToSend);
            } else {
                formData.append("file", documentFileToSend);
            }

            if (currentConversationId !== null) {
                formData.append("conversation_id", currentConversationId);
            }

            requestOptions = {
                method: "POST",
                body: formData,
                signal: activeRequestController.signal
            };
        } else {
            requestOptions = {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    question: text,
                    conversation_id: currentConversationId
                }),
                signal: activeRequestController.signal
            };
        }

        const response = await fetch("/ask", requestOptions);

        const data = await response.json();
        waiting.remove();

        if (data.login_required || response.status === 401) {
            if (imageFileToSend) showSelectedImage(imageFileToSend);
            if (documentFileToSend) showSelectedDocument(documentFileToSend);
            window.location.href = "/";
            return;
        }

        if (data.daily_limit_reached || response.status === 429) {
            if (imageFileToSend) showSelectedImage(imageFileToSend);
            if (documentFileToSend) showSelectedDocument(documentFileToSend);
            showError("Today's usage limit has been reached. Please try again tomorrow.");
            return;
        }

        if (!response.ok || data.error) {
            if (imageFileToSend) showSelectedImage(imageFileToSend);
            if (documentFileToSend) showSelectedDocument(documentFileToSend);
            showError(data.error || "Something went wrong. Please try again.");
            return;
        }

        if (!data.answer) {
            if (imageFileToSend) showSelectedImage(imageFileToSend);
            if (documentFileToSend) showSelectedDocument(documentFileToSend);
            showError("GARONA AI returned an empty response. Please try again.");
            return;
        }

        if (data.conversation_id) {
            currentConversationId = data.conversation_id;
        }

        addMessage("assistant", data.answer);

        clearSelectedImage();
        clearSelectedDocument();

        await loadConversations();

    } catch (error) {
        waiting.remove();
        if (imageFileToSend) showSelectedImage(imageFileToSend);
        if (documentFileToSend) showSelectedDocument(documentFileToSend);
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
    if ((!text && !selectedImageFile && !selectedDocumentFile) || isSending) return;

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

cameraBtn.addEventListener("click", () => {
    attachmentMenu.classList.remove("open");
    cameraInput.click();
});

cameraInput.addEventListener("change", () => {
    const file = cameraInput.files[0];
    if (!file) return;

    const allowedTypes = ["image/png", "image/jpeg", "image/webp"];

    if (!allowedTypes.includes(file.type)) {
        voiceStatus.textContent = "Please select a PNG, JPG, JPEG or WEBP image.";
        cameraInput.value = "";
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        voiceStatus.textContent = "Image is too large. Maximum size is 10 MB.";
        cameraInput.value = "";
        return;
    }

    showSelectedImage(file);
    voiceStatus.textContent = "Photo captured. Ask Garona a question about it.";
    cameraInput.value = "";
});

fileInput.addEventListener("change", () => {
    const file = fileInput.files[0];
    if (!file) return;

    const extension = file.name.split(".").pop().toLowerCase();
    const allowedExtensions = ["pdf", "docx", "txt"];

    if (!allowedExtensions.includes(extension)) {
        fileInput.value = "";
        voiceStatus.textContent = "Please select a PDF, DOCX or TXT document.";
        return;
    }

    if (file.size === 0) {
        fileInput.value = "";
        voiceStatus.textContent = "This document is empty.";
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        fileInput.value = "";
        voiceStatus.textContent = "Document is too large. Maximum size is 10 MB.";
        return;
    }

    showSelectedDocument(file);
    voiceStatus.textContent = "Document attached. Ask Garona a question about it.";
});

imageInput.addEventListener("change", () => {
    const file = imageInput.files[0];
    if (!file) return;

    const allowedTypes = ["image/png", "image/jpeg", "image/webp"];

    if (!allowedTypes.includes(file.type)) {
        clearSelectedImage();
        voiceStatus.textContent = "Please select a PNG, JPG, JPEG or WEBP image.";
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        clearSelectedImage();
        voiceStatus.textContent = "Image is too large. Maximum size is 10 MB.";
        return;
    }

    showSelectedImage(file);
    voiceStatus.textContent = "Image attached. Ask Garona a question about it.";
});

document.addEventListener("click", () => {
    attachmentMenu.classList.remove("open");
});

/* GARONA CONVERSATIONAL VOICE MODE */

const voiceMode = document.getElementById("voiceMode");
const voiceOrb = document.getElementById("voiceOrb");
const voiceModeStatus = document.getElementById("voiceModeStatus");
const voiceModeHint = document.getElementById("voiceModeHint");
const voiceTranscript = document.getElementById("voiceTranscript");
const voiceResponse = document.getElementById("voiceResponse");
const voiceMuteBtn = document.getElementById("voiceMuteBtn");
const voiceMuteIcon = document.getElementById("voiceMuteIcon");
const voiceMuteLabel = document.getElementById("voiceMuteLabel");
const voiceEndBtn = document.getElementById("voiceEndBtn");
const voiceCloseBtn = document.getElementById("voiceCloseBtn");

const VoiceRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;

let voiceModeActive = false;
let voiceMuted = false;
let voiceProcessing = false;
let voicePendingText = "";
let voiceSilenceTimer = null;
let voiceAudio = null;
let voiceRestartTimer = null;

function scheduleVoiceListening(delay) {
    clearTimeout(voiceRestartTimer);
    voiceRestartTimer = setTimeout(() => {
        voiceRestartTimer = null;
        startVoiceListening();
    }, delay);
}

function setVoiceState(state, status, hint) {
    voiceOrb.dataset.state = state;
    voiceModeStatus.textContent = status;
    voiceModeHint.textContent = hint;
}

function startVoiceListening() {
    if (!voiceModeActive || voiceMuted || voiceProcessing || !recognition) return;

    try {
        recognition.start();
    } catch (error) {
        // Recognition may already be starting or listening.
    }
}

function stopVoiceListening() {
    clearTimeout(voiceSilenceTimer);
    clearTimeout(voiceRestartTimer);
    voiceRestartTimer = null;

    if (recognition) {
        try {
            recognition.stop();
        } catch (error) {}
    }
}

function openVoiceMode() {
    if (!VoiceRecognition) {
        voiceStatus.textContent =
            "Voice recognition is not supported in this browser. Try a supported browser.";
        return;
    }

    voiceModeActive = true;
    voiceMuted = false;
    voiceProcessing = false;
    voicePendingText = "";

    voiceMode.hidden = false;
    voiceTranscript.textContent = "";
    voiceResponse.textContent = "";
    voiceMuteIcon.textContent = "Ⅱ";
    voiceMuteLabel.textContent = "Mute";

    recognition = new VoiceRecognition();
    recognition.lang = "en-IN";
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onstart = () => {
        if (voiceModeActive && !voiceMuted && !voiceProcessing) {
            setVoiceState("listening", "Listening...", "Speak naturally. Garona is listening.");
        }
    };

    recognition.onresult = event => {
        let interim = "";

        for (let i = event.resultIndex; i < event.results.length; i++) {
            const transcript = event.results[i][0].transcript;

            if (event.results[i].isFinal) {
                voicePendingText += transcript + " ";
            } else {
                interim += transcript;
            }
        }

        voiceTranscript.textContent =
            (voicePendingText + interim).trim();

        if (voicePendingText.trim()) {
            clearTimeout(voiceSilenceTimer);
            voiceSilenceTimer = setTimeout(() => {
                stopVoiceListening();
            }, 1200);
        }
    };

    recognition.onerror = event => {
        if (!voiceModeActive) return;

        if (event.error === "not-allowed") {
            setVoiceState("error", "Microphone access denied",
                "Allow microphone access in your browser settings.");
            voiceModeActive = false;
            return;
        }

        if (event.error !== "no-speech" && event.error !== "aborted") {
            setVoiceState("error", "Microphone problem",
                "Please check your microphone and try again.");
        }
    };

    recognition.onend = () => {
        if (!voiceModeActive) return;

        if (voicePendingText.trim() && !voiceProcessing && !voiceMuted) {
            const question = voicePendingText.trim();
            voicePendingText = "";
            sendVoiceTurn(question);
            return;
        }

        if (!voiceMuted && !voiceProcessing) {
            setVoiceState("listening", "Listening...",
                "Speak naturally. Garona is listening.");
            scheduleVoiceListening(300);
        }
    };

    startVoiceListening();
}

async function sendVoiceTurn(question) {
    if (!voiceModeActive || voiceProcessing || !question) return;

    voiceProcessing = true;
    stopVoiceListening();

    voiceTranscript.textContent = question;
    voiceResponse.textContent = "";

    setVoiceState("thinking", "Thinking...",
        "Garona is preparing your answer.");

    addMessage("user", question);

    try {
        const response = await fetch("/ask_voice", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                question: question,
                conversation_id: currentConversationId
            })
        });

        const data = await response.json();

        if (data.login_required || response.status === 401) {
            endVoiceMode();
            window.location.href = "/";
            return;
        }

        if (data.daily_limit_reached || response.status === 429) {
            setVoiceState("error", "Daily limit reached",
                "Please try again tomorrow.");
            voiceProcessing = false;
            return;
        }

        if (!response.ok || data.error || !data.answer) {
            throw new Error(data.error || "Garona could not answer.");
        }

        if (data.conversation_id) {
            currentConversationId = data.conversation_id;
        }

        addMessage("assistant", data.answer);
        voiceResponse.textContent = data.answer;

        await loadConversations();

        if (data.audio_url && voiceModeActive) {
            setVoiceState("speaking", "Garona is speaking...",
                "Listen to the answer.");

            voiceAudio = new Audio(data.audio_url);

            voiceAudio.onended = () => {
                voiceAudio = null;
                voiceProcessing = false;

                if (voiceModeActive && !voiceMuted) {
                    setVoiceState("listening", "Listening...",
                        "You can ask another question.");
                    startVoiceListening();
                }
            };

            voiceAudio.onerror = () => {
                voiceAudio = null;
                voiceProcessing = false;

                if (voiceModeActive && !voiceMuted) {
                    setVoiceState("listening", "Listening...",
                        "You can ask another question.");
                    startVoiceListening();
                }
            };

            try {
                await voiceAudio.play();
            } catch (error) {
                voiceAudio = null;
                voiceProcessing = false;

                if (voiceModeActive && !voiceMuted) {
                    setVoiceState("listening", "Listening...",
                        "Audio could not play. You can continue speaking.");
                    startVoiceListening();
                }
            }
        } else {
            voiceProcessing = false;
            setVoiceState("listening", "Listening...",
                "Voice response unavailable. You can continue speaking.");

            if (voiceModeActive && !voiceMuted) {
                startVoiceListening();
            }
        }

    } catch (error) {
        console.error("Voice chat error:", error);

        voiceProcessing = false;
        setVoiceState("error", "Something went wrong",
            error.message || "Please try speaking again.");

        if (voiceModeActive && !voiceMuted) {
            scheduleVoiceListening(1500);
        }
    }
}

function toggleVoiceMute() {
    if (!voiceModeActive) return;

    voiceMuted = !voiceMuted;

    if (voiceMuted) {
        stopVoiceListening();
        voiceMuteIcon.textContent = "▶";
        voiceMuteLabel.textContent = "Unmute";

        if (!voiceProcessing) {
            setVoiceState("muted", "Microphone muted",
                "Unmute when you are ready to speak.");
        }
    } else {
        voiceMuteIcon.textContent = "Ⅱ";
        voiceMuteLabel.textContent = "Mute";

        if (!voiceProcessing) {
            setVoiceState("listening", "Listening...",
                "Speak naturally. Garona is listening.");
            startVoiceListening();
        }
    }
}

function endVoiceMode() {
    voiceModeActive = false;
    voiceMuted = false;
    voiceProcessing = false;
    voicePendingText = "";

    clearTimeout(voiceSilenceTimer);
    stopVoiceListening();

    if (voiceAudio) {
        voiceAudio.pause();
        voiceAudio.currentTime = 0;
        voiceAudio = null;
    }

    voiceMode.hidden = true;
    voiceOrb.dataset.state = "";
}


// SPEECH-TO-TEXT DICTATION
let dictationActive = false;
let dictationFinalText = "";
const originalMicMarkup = voiceBtn.innerHTML;

function resetDictationButton() {
    dictationActive = false;
    voiceBtn.classList.remove("is-recording");
    voiceBtn.innerHTML = originalMicMarkup;
    voiceBtn.setAttribute("aria-label", "Start speech-to-text");
    voiceBtn.title = "Speech to text";
}

function toggleDictation() {
    if (!VoiceRecognition) {
        voiceStatus.textContent =
            "Speech recognition is not supported in this browser.";
        return;
    }

    if (dictationActive) {
        try {
            recognition?.stop();
        } catch (error) {
            resetDictationButton();
        }
        return;
    }

    if (recognition) return;

    dictationActive = true;
    dictationFinalText = "";

    voiceBtn.classList.add("is-recording");
    voiceBtn.setAttribute("aria-label", "Stop recording");
    voiceBtn.title = "Stop recording";
    voiceBtn.innerHTML = `
        <svg viewBox="0 0 24 24" width="20" height="20"
             fill="currentColor">
            <rect x="6" y="6" width="12" height="12" rx="2"/>
        </svg>`;

    voiceStatus.textContent = "Listening... Tap the microphone to stop.";

    recognition = new VoiceRecognition();
    recognition.lang = "en-IN";
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onresult = event => {
        let interimText = "";

        for (let i = event.resultIndex; i < event.results.length; i++) {
            const transcript = event.results[i][0].transcript;

            if (event.results[i].isFinal) {
                dictationFinalText += transcript + " ";
            } else {
                interimText += transcript;
            }
        }

        if (interimText) {
            voiceStatus.textContent = "Hearing: " + interimText;
        }
    };

    recognition.onerror = event => {
        if (event.error !== "aborted" && event.error !== "no-speech") {
            voiceStatus.textContent =
                "Recording error: " + event.error;
        }
    };

    recognition.onend = () => {
        const transcript = dictationFinalText.trim();

        recognition = null;
        resetDictationButton();

        if (transcript) {
            input.value = (input.value.trim()
                ? input.value.trim() + " "
                : "") + transcript;

            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.focus();
            voiceStatus.textContent = "Speech added. Review and send.";
        } else if (dictationActive === false) {
            voiceStatus.textContent = "No speech detected.";
        }
    };

    try {
        recognition.start();
    } catch (error) {
        recognition = null;
        resetDictationButton();
        voiceStatus.textContent = "Could not start microphone. Try again.";
    }
}

voiceBtn.addEventListener("click", toggleDictation);
voiceModeBtn.addEventListener("click", openVoiceMode);

voiceMuteBtn.addEventListener("click", toggleVoiceMute);
voiceEndBtn.addEventListener("click", endVoiceMode);
voiceCloseBtn.addEventListener("click", endVoiceMode);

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


/* ===== GARONA IMAGE EDITOR ===== */

const imageEditorModal = document.getElementById("imageEditorModal");
const imageEditorCanvas = document.getElementById("imageEditorCanvas");
const editorContext = imageEditorCanvas.getContext("2d");

const closeImageEditorBtn = document.getElementById("closeImageEditor");
const cancelImageEditBtn = document.getElementById("cancelImageEdit");
const saveImageEditBtn = document.getElementById("saveImageEdit");
const cropImageBtn = document.getElementById("cropImageBtn");
const rotateImageBtn = document.getElementById("rotateImageBtn");
const drawImageBtn = document.getElementById("drawImageBtn");
const undoImageBtn = document.getElementById("undoImageBtn");

let editorHistory = [];
let editorCropMode = false;
let editorDrawMode = false;
let editorPointerDown = false;
let editorStartPoint = null;
let editorCropRect = null;
let editorBaseImage = null;
let editorCropSource = null;

function saveEditorHistory() {
    if (editorHistory.length >= 12) {
        editorHistory.shift();
    }

    editorHistory.push(imageEditorCanvas.toDataURL("image/png"));
}

function restoreEditorHistory() {
    const previous = editorHistory.pop();
    if (!previous) return;

    const image = new Image();

    image.onload = () => {
        imageEditorCanvas.width = image.width;
        imageEditorCanvas.height = image.height;
        editorContext.clearRect(
            0, 0, imageEditorCanvas.width, imageEditorCanvas.height
        );
        editorContext.drawImage(image, 0, 0);
        editorCropRect = null;
        editorCropSource = null;
        editorCropMode = false;
        editorDrawMode = false;
        editorPointerDown = false;
        updateEditorButtons();
    };

    image.src = previous;
}

function updateEditorButtons() {
    cropImageBtn.classList.toggle("active", editorCropMode);
    drawImageBtn.classList.toggle("active", editorDrawMode);

    cropImageBtn.textContent =
        editorCropRect ? "Apply crop" :
        editorCropMode ? "Select area…" : "Crop";

    undoImageBtn.disabled = editorHistory.length === 0;
}

function openImageEditor(startInMarkup = false) {
    if (!selectedImageFile) return;

    const image = new Image();

    image.onload = () => {
        editorBaseImage = image;
        imageEditorCanvas.width = image.naturalWidth;
        imageEditorCanvas.height = image.naturalHeight;

        editorContext.clearRect(
            0, 0, imageEditorCanvas.width, imageEditorCanvas.height
        );
        editorContext.drawImage(image, 0, 0);

        editorHistory = [];
        editorCropMode = false;
        editorDrawMode = startInMarkup;
        editorCropRect = null;
        editorCropSource = null;

        updateEditorButtons();
        imageEditorModal.hidden = false;
    };

    image.onerror = () => {
        voiceStatus.textContent = "Could not open this image for editing.";
    };

    image.src = URL.createObjectURL(selectedImageFile);
}

function closeImageEditor() {
    imageEditorModal.hidden = true;
    editorPointerDown = false;
    editorCropMode = false;
    editorDrawMode = false;
    editorCropRect = null;
    editorCropSource = null;
    editorPointerDown = false;
}

function getCanvasPoint(event) {
    const rect = imageEditorCanvas.getBoundingClientRect();

    return {
        x: (event.clientX - rect.left) *
            (imageEditorCanvas.width / rect.width),
        y: (event.clientY - rect.top) *
            (imageEditorCanvas.height / rect.height)
    };
}

function redrawCropOverlay() {
    if (!editorCropSource || !editorCropRect) return;

    editorContext.clearRect(
        0, 0, imageEditorCanvas.width, imageEditorCanvas.height
    );
    editorContext.drawImage(editorCropSource, 0, 0);

    const { x, y, width, height } = editorCropRect;

    editorContext.save();
    editorContext.strokeStyle = "#39A9FF";
    editorContext.lineWidth = Math.max(
        2, imageEditorCanvas.width / 500
    );
    editorContext.setLineDash([8, 5]);
    editorContext.strokeRect(x, y, width, height);
    editorContext.restore();
}

function cancelCropSelection() {
    if (editorCropSource) {
        editorContext.clearRect(
            0, 0, imageEditorCanvas.width, imageEditorCanvas.height
        );
        editorContext.drawImage(editorCropSource, 0, 0);
    }

    editorCropSource = null;
    editorCropRect = null;
    editorCropMode = false;
}

cropImageBtn.addEventListener("click", () => {
    if (editorCropRect) {
        const { x, y, width, height } = editorCropRect;

        if (width < 5 || height < 5 || !editorCropSource) {
            if (editorCropSource) {
                editorContext.clearRect(
                    0, 0, imageEditorCanvas.width, imageEditorCanvas.height
                );
                editorContext.drawImage(editorCropSource, 0, 0);
            }

            editorCropRect = null;
            editorCropSource = null;
            editorCropMode = false;
            updateEditorButtons();
            return;
        }

        saveEditorHistory();

        const cropped = document.createElement("canvas");
        cropped.width = Math.round(width);
        cropped.height = Math.round(height);

        cropped.getContext("2d").drawImage(
            editorCropSource,
            x, y, width, height,
            0, 0, cropped.width, cropped.height
        );

        imageEditorCanvas.width = cropped.width;
        imageEditorCanvas.height = cropped.height;
        editorContext.drawImage(cropped, 0, 0);

        editorCropRect = null;
        editorCropSource = null;
        editorCropMode = false;
        updateEditorButtons();
        return;
    }

    if (editorCropMode && editorCropSource) {
        editorContext.clearRect(
            0, 0, imageEditorCanvas.width, imageEditorCanvas.height
        );
        editorContext.drawImage(editorCropSource, 0, 0);
    }

    editorCropMode = !editorCropMode;
    editorDrawMode = false;
    editorCropRect = null;
    editorCropSource = null;
    updateEditorButtons();
});

rotateImageBtn.addEventListener("click", () => {
    cancelCropSelection();
    saveEditorHistory();

    const oldWidth = imageEditorCanvas.width;
    const oldHeight = imageEditorCanvas.height;

    const rotated = document.createElement("canvas");
    rotated.width = oldHeight;
    rotated.height = oldWidth;

    const context = rotated.getContext("2d");
    context.translate(rotated.width / 2, rotated.height / 2);
    context.rotate(Math.PI / 2);
    context.drawImage(
        imageEditorCanvas,
        -oldWidth / 2,
        -oldHeight / 2
    );

    imageEditorCanvas.width = rotated.width;
    imageEditorCanvas.height = rotated.height;
    editorContext.drawImage(rotated, 0, 0);

    editorCropRect = null;
    editorCropMode = false;
    updateEditorButtons();
});

drawImageBtn.addEventListener("click", () => {
    cancelCropSelection();
    editorDrawMode = !editorDrawMode;
    updateEditorButtons();
});

undoImageBtn.addEventListener("click", restoreEditorHistory);

imageEditorCanvas.addEventListener("pointerdown", event => {
    if (!editorCropMode && !editorDrawMode) return;

    event.preventDefault();
    imageEditorCanvas.setPointerCapture(event.pointerId);
    editorPointerDown = true;
    editorStartPoint = getCanvasPoint(event);

    if (editorDrawMode) {
        saveEditorHistory();
        editorContext.beginPath();
        editorContext.moveTo(editorStartPoint.x, editorStartPoint.y);
        editorContext.strokeStyle = "#ff3b30";
        editorContext.lineWidth = Math.max(
            4, imageEditorCanvas.width / 180
        );
        editorContext.lineCap = "round";
        editorContext.lineJoin = "round";
    } else {
        editorCropSource = document.createElement("canvas");
        editorCropSource.width = imageEditorCanvas.width;
        editorCropSource.height = imageEditorCanvas.height;
        editorCropSource.getContext("2d").drawImage(
            imageEditorCanvas, 0, 0
        );

        editorCropRect = {
            x: editorStartPoint.x,
            y: editorStartPoint.y,
            width: 0,
            height: 0
        };
    }
});

imageEditorCanvas.addEventListener("pointermove", event => {
    if (!editorPointerDown) return;

    const point = getCanvasPoint(event);

    if (editorDrawMode) {
        editorContext.lineTo(point.x, point.y);
        editorContext.stroke();
    } else if (editorCropMode) {
        const left = Math.min(editorStartPoint.x, point.x);
        const top = Math.min(editorStartPoint.y, point.y);

        editorCropRect = {
            x: left,
            y: top,
            width: Math.abs(point.x - editorStartPoint.x),
            height: Math.abs(point.y - editorStartPoint.y)
        };

        redrawCropOverlay();
    }
});

function finishEditorPointer() {
    editorPointerDown = false;
    if (editorCropMode) updateEditorButtons();
}

imageEditorCanvas.addEventListener("pointerup", finishEditorPointer);
imageEditorCanvas.addEventListener("pointercancel", finishEditorPointer);

closeImageEditorBtn.addEventListener("click", closeImageEditor);
cancelImageEditBtn.addEventListener("click", closeImageEditor);

saveImageEditBtn.addEventListener("click", () => {
    if (!selectedImageFile) return;

    const mimeType = selectedImageFile.type || "image/png";

    imageEditorCanvas.toBlob(blob => {
        if (!blob) {
            voiceStatus.textContent = "Could not save the edited image.";
            return;
        }

        const editedFile = new File(
            [blob],
            selectedImageFile.name,
            { type: mimeType, lastModified: Date.now() }
        );

        showSelectedImage(editedFile);
        closeImageEditor();
        voiceStatus.textContent = "Edited image ready to send.";
    }, mimeType);
});

imageEditorModal.addEventListener("click", event => {
    if (event.target === imageEditorModal) {
        closeImageEditor();
    }
});

// GARONA AI — Appearance / Theme settings
(() => {
    function applyTheme(theme) {
        const validTheme = ["system", "light", "dark"].includes(theme)
            ? theme : "system";

        document.documentElement.dataset.theme = validTheme;
        localStorage.setItem("garona-theme", validTheme);

        document.querySelectorAll("[data-theme-choice]").forEach(button => {
            const selected = button.dataset.themeChoice === validTheme;
            button.classList.toggle("selected", selected);
            button.setAttribute("aria-pressed", String(selected));
        });
    }

    window.applyGaronaTheme = applyTheme;
    applyTheme(localStorage.getItem("garona-theme") || "system");
})();

// GARONA AI — Settings panel
(() => {
    const overlay = document.getElementById("settingsOverlay");
    const openButton = document.getElementById("settingsTrigger");
    const closeButton = document.getElementById("closeSettings");
    const panel = document.getElementById("settingsPanel");

    if (!overlay || !openButton || !closeButton || !panel) return;

    function openSettings() {
        overlay.hidden = false;
        openButton.setAttribute("aria-expanded", "true");
        closeButton.focus();
    }

    function closeSettings() {
        overlay.hidden = true;
        openButton.setAttribute("aria-expanded", "false");
        openButton.focus();
    }

    openButton.addEventListener("click", openSettings);
    closeButton.addEventListener("click", closeSettings);

    overlay.addEventListener("click", event => {
        if (event.target === overlay) closeSettings();
    });

    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && !overlay.hidden) {
            closeSettings();
        }
    });

    // Keep Settings appearance buttons synchronized with the main theme menu.
    const themeButtons = panel.querySelectorAll("[data-theme-choice]");

    themeButtons.forEach(button => {
        button.addEventListener("click", () => {
            const theme = button.dataset.themeChoice;
            if (window.applyGaronaTheme) {
                window.applyGaronaTheme(theme);
            }
        });
    });

    // Synchronize selected appearance when Settings is opened.
    openButton.addEventListener("click", () => {
        const currentTheme =
            localStorage.getItem("garona-theme") || "system";

        themeButtons.forEach(button => {
            const selected = button.dataset.themeChoice === currentTheme;
            button.classList.toggle("selected", selected);
            button.setAttribute("aria-pressed", String(selected));
        });
    });
})();
