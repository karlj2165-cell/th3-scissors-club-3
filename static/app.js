
const socket = io();

const $ = id => document.getElementById(id);

const joinPanel = $("joinPanel");
const chatPanel = $("chatPanel");
const joinForm = $("joinForm");
const usernameInput = $("usernameInput");
const joinError = $("joinError");
const myUsernameLabel = $("myUsername");
const onlineUsersBox = $("onlineUsers");
const messagesBox = $("messages");
const messageForm = $("messageForm");
const messageInput = $("messageInput");
const chatError = $("chatError");
const chatSubtitle = $("chatSubtitle");
const leaveButton = $("leaveButton");

let myUsername = "";
let activeMode = "public";
let activePrivate = "";
let joined = false;

let publicMessages = [];
let privateMessages = [];

// -------------------------
// ERROR DISPLAY
// -------------------------

function showError(message) {
    chatError.textContent = message || "";
}

// -------------------------
// MESSAGE DISPLAY
// -------------------------

function addMessage(item, mine = false) {
    const box = document.createElement("div");
    box.className = "message" + (mine ? " mine" : "");

    const author = document.createElement("strong");
    author.textContent = item.author || "Guest";

    const message = document.createElement("p");
    message.textContent = item.message || "";

    const time = document.createElement("small");
    time.textContent = item.time || "";

    box.append(author, message, time);
    messagesBox.appendChild(box);

    messagesBox.scrollTop = messagesBox.scrollHeight;
}

function addSystemMessage(message) {
    const element = document.createElement("div");
    element.className = "system-message";
    element.textContent = message;

    messagesBox.appendChild(element);
    messagesBox.scrollTop = messagesBox.scrollHeight;
}

function clearMessages() {
    messagesBox.replaceChildren();
}

// -------------------------
// PUBLIC CHAT HISTORY
// -------------------------

function renderPublicMessages() {
    clearMessages();

    publicMessages.forEach(item => {
        addMessage(item, item.author === myUsername);
    });
}

socket.on("public_history", history => {
    publicMessages = Array.isArray(history) ? history : [];

    if (activeMode === "public") {
        renderPublicMessages();
    }
});

socket.on("public_message", item => {
    publicMessages.push(item);

    if (activeMode === "public") {
        addMessage(item, item.author === myUsername);
    }
});

socket.on("system_message", data => {
    if (activeMode === "public") {
        addSystemMessage(data.message);
    }
});

// -------------------------
// CHAT MODE
// -------------------------

function setMode(mode) {
    activeMode = mode;

    clearMessages();
    showError("");

    document.querySelectorAll(".tab").forEach(button => {
        button.classList.toggle(
            "active",
            button.dataset.mode === mode
        );
    });

    if (mode === "public") {
        activePrivate = "";

        chatSubtitle.textContent =
            "Everyone can see public messages.";

        renderPublicMessages();

    } else if (mode === "private") {

        chatSubtitle.textContent = activePrivate
            ? `Private conversation with ${activePrivate}.`
            : "Choose a guest from the online list to start a private chat.";

        if (activePrivate) {
            socket.emit("request_private_history", {
                to: activePrivate
            });
        }

    } else if (mode === "developer") {

        activePrivate = "";

        chatSubtitle.textContent =
            "Send a private message to AC/ALI, the developer.";

        socket.emit("request_developer_history");
    }
}

// -------------------------
// ONLINE USERS
// -------------------------

function renderOnlineUsers(users) {
    onlineUsersBox.replaceChildren();

    const otherUsers = (users || []).filter(
        user => user.username !== myUsername
    );

    if (!otherUsers.length) {
        const note = document.createElement("p");
        note.textContent = "No other guests online.";
        onlineUsersBox.appendChild(note);
        return;
    }

    otherUsers.forEach(user => {
        const button = document.createElement("button");

        button.className = "online-user";
        button.textContent = "● " + user.username;

        if (
            activeMode === "private" &&
            activePrivate === user.username
        ) {
            button.classList.add("selected");
        }

        button.addEventListener("click", () => {
            activePrivate = user.username;
            setMode("private");
            renderOnlineUsers(users);
        });

        onlineUsersBox.appendChild(button);
    });
}

socket.on("online_users", users => {
    renderOnlineUsers(users);
});

// -------------------------
// JOIN CHAT
// -------------------------

joinForm.addEventListener("submit", event => {
    event.preventDefault();

    joinError.textContent = "";

    const username = usernameInput.value.trim();

    if (!username) {
        joinError.textContent = "Please enter a username.";
        return;
    }

    socket.emit("join_chat", {
        username: username
    });
});

socket.on("join_success", data => {
    myUsername = data.username;
    joined = true;

    myUsernameLabel.textContent = myUsername;

    joinPanel.hidden = true;
    chatPanel.hidden = false;

    setMode("public");
});

socket.on("error_message", data => {
    const message = data?.message || "Something went wrong.";

    if (!joined) {
        joinError.textContent = message;
    } else {
        showError(message);
    }
});

// -------------------------
// PRIVATE CHAT
// -------------------------

socket.on("private_message", item => {
    const belongsToCurrentChat =
        item.author === activePrivate ||
        (
            item.author === myUsername &&
            item.to === activePrivate
        );

    if (belongsToCurrentChat) {
        if (activeMode === "private") {
            addMessage(item, item.author === myUsername);
        }
    }
});

socket.on("private_history", data => {
    if (
        activeMode !== "private" ||
        data.to !== activePrivate
    ) {
        return;
    }

    clearMessages();

    privateMessages = data.messages || [];

    privateMessages.forEach(item => {
        addMessage(item, item.author === myUsername);
    });
});

// -------------------------
// DEVELOPER CHAT
// -------------------------

socket.on("developer_history", history => {
    if (activeMode !== "developer") return;

    clearMessages();

    (history || []).forEach(item => {
        addMessage(item, item.author === myUsername);
    });
});

socket.on("developer_message_sent", item => {
    if (activeMode === "developer") {
        addMessage(item, true);
    }
});

socket.on("developer_reply", item => {
    if (activeMode === "developer") {
        addMessage(item, false);
    }
});

// -------------------------
// CHAT TABS
// -------------------------

document.querySelectorAll(".tab").forEach(button => {
    button.addEventListener("click", () => {
        setMode(button.dataset.mode);
    });
});

// -------------------------
// SEND MESSAGE
// -------------------------

messageForm.addEventListener("submit", event => {
    event.preventDefault();

    const message = messageInput.value.trim();

    if (!message || !joined) return;

    showError("");

    if (activeMode === "public") {

        socket.emit("public_message", {
            message: message
        });

    } else if (activeMode === "private") {

        if (!activePrivate) {
            showError("Choose a guest first.");
            return;
        }

        socket.emit("private_message", {
            to: activePrivate,
            message: message
        });

    } else if (activeMode === "developer") {

        socket.emit("developer_message", {
            message: message
        });
    }

    messageInput.value = "";
    messageInput.focus();
});

// -------------------------
// REMOVE NOTICE
// -------------------------

socket.on("removed", data => {
    alert(data.message || "You were removed from the chat.");
    location.reload();
});

// -------------------------
// LEAVE CHAT
// -------------------------

leaveButton.addEventListener("click", () => {
    if (confirm("Are you sure you want to leave the chat?")) {
        location.reload();
    }
});

