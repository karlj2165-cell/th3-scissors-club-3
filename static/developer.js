
const app = document.getElementById("developerApp");
const token = app?.dataset.token || "";

const loginForm = document.getElementById("devLoginForm");
const accessKeyInput = document.getElementById("devAccessKey");
const loginMessage = document.getElementById("devLoginMessage");
const dashboard = document.getElementById("devDashboard");
const inbox = document.getElementById("devInbox");
const guestList = document.getElementById("devGuestList");
const logoutButton = document.getElementById("devLogout");

let refreshTimer = null;

async function api(endpoint, options = {}) {
    const response = await fetch(`/api/${endpoint}/${encodeURIComponent(token)}`, {
        ...options,
        credentials: "same-origin",
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.error || "Something went wrong.");
    }

    return data;
}

function addText(parent, tag, value) {
    const element = document.createElement(tag);
    element.textContent = value ?? "";
    parent.appendChild(element);
    return element;
}

function makeCard() {
    const card = document.createElement("div");
    card.style.cssText = `
        background:#fff7fb;
        border:1px solid #f0c5d6;
        border-radius:12px;
        padding:14px;
        margin:12px 0;
        overflow-wrap:anywhere;
    `;
    return card;
}

function showDashboard() {
    loginForm.hidden = true;
    dashboard.hidden = false;

    loadInbox();
    loadGuests();

    if (refreshTimer) clearInterval(refreshTimer);

    refreshTimer = setInterval(() => {
        loadInbox();
        loadGuests();
    }, 5000);
}

function showLogin() {
    dashboard.hidden = true;
    loginForm.hidden = false;

    if (refreshTimer) {
        clearInterval(refreshTimer);
        refreshTimer = null;
    }
}

async function loadInbox() {
    try {
        const data = await api("dev-inbox");
        inbox.replaceChildren();

        const conversations = data.conversations || [];

        if (!conversations.length) {
            addText(inbox, "p", "No messages yet.");
            return;
        }

        conversations.forEach(thread => {
            const card = makeCard();

            addText(card, "h3", thread.username);

            (thread.messages || []).forEach(item => {
                const messageBox = document.createElement("div");
                messageBox.style.cssText = `
                    padding:9px;
                    margin:7px 0;
                    background:white;
                    border-radius:8px;
                    border:1px solid #f3d7e3;
                `;

                addText(messageBox, "strong", item.author || "Guest");
                addText(messageBox, "p", item.message || "");

                if (item.time) {
                    addText(messageBox, "small", item.time);
                }

                card.appendChild(messageBox);
            });

            const replyForm = document.createElement("form");
            replyForm.style.cssText = "display:flex;gap:8px;margin-top:12px;";

            const replyInput = document.createElement("input");
            replyInput.type = "text";
            replyInput.placeholder = "Write a private reply...";
            replyInput.required = true;
            replyInput.maxLength = 2000;
            replyInput.style.cssText = "flex:1;min-width:0;";

            const sendButton = document.createElement("button");
            sendButton.type = "submit";
            sendButton.textContent = "Send";

            replyForm.append(replyInput, sendButton);

            replyForm.addEventListener("submit", async event => {
                event.preventDefault();

                const message = replyInput.value.trim();
                if (!message) return;

                sendButton.disabled = true;

                try {
                    await api("dev-reply", {
                        method: "POST",
                        body: JSON.stringify({
                            username: thread.username,
                            message
                        })
                    });

                    replyInput.value = "";
                    await loadInbox();
                } catch (error) {
                    alert(error.message);
                } finally {
                    sendButton.disabled = false;
                }
            });

            card.appendChild(replyForm);
            inbox.appendChild(card);
        });
    } catch (error) {
        inbox.textContent = error.message;

        if (error.message.toLowerCase().includes("authorized")) {
            showLogin();
        }
    }
}

async function loadGuests() {
    try {
        const data = await api("dev-users");
        guestList.replaceChildren();

        const users = data.users || [];

        if (!users.length) {
            addText(guestList, "p", "No guests are online.");
            return;
        }

        users.forEach(user => {
            const card = makeCard();

            addText(card, "strong", user.username);

            const removeButton = document.createElement("button");
            removeButton.type = "button";
            removeButton.textContent = "Remove Guest";
            removeButton.style.marginTop = "10px";

            removeButton.addEventListener("click", async () => {
                if (!confirm(`Remove ${user.username}?`)) return;

                try {
                    await api("dev-remove", {
                        method: "POST",
                        body: JSON.stringify({ username: user.username })
                    });

                    await loadGuests();
                } catch (error) {
                    alert(error.message);
                }
            });

            card.appendChild(removeButton);
            guestList.appendChild(card);
        });
    } catch (error) {
        guestList.textContent = error.message;
    }
}

loginForm.addEventListener("submit", async event => {
    event.preventDefault();

    if (!token) {
        loginMessage.textContent = "Private page token is missing.";
        return;
    }

    loginMessage.textContent = "Checking access...";

    try {
        await api("dev-login", {
            method: "POST",
            body: JSON.stringify({
                access_key: accessKeyInput.value
            })
        });

        accessKeyInput.value = "";
        loginMessage.textContent = "";
        showDashboard();
    } catch (error) {
        loginMessage.textContent = error.message;
    }
});

logoutButton.addEventListener("click", async () => {
    try {
        await api("dev-logout", {
            method: "POST",
            body: JSON.stringify({})
        });
    } catch (error) {
        console.error(error);
    }

    showLogin();
    loginMessage.textContent = "You have logged out.";
});

async function checkLogin() {
    if (!token) {
        loginMessage.textContent = "Private page token is missing.";
        return;
    }

    try {
        await api("dev-status");
        showDashboard();
    } catch (error) {
        showLogin();
    }
}

checkLogin();
