const socket = io();
const $ = id => document.getElementById(id);
let myUsername = "", myName = "", activeMode = "public", activePrivate = "";
const joinPanel = $("joinPanel"), chatPanel = $("chatPanel"), messages = $("messages");

function showMessage(item, mode) {
  const div = document.createElement("div");
  const mine = item.username === myUsername || item.from === myUsername;
  div.className = "msg" + (mine ? " mine" : "");
  const author = mode === "private" ? (item.from === myUsername ? "You" : item.from_name) : (item.username === myUsername ? "You" : item.name);
  const strong = document.createElement("strong"); strong.textContent = author;
  const p = document.createElement("p"); p.textContent = item.message;
  const time = document.createElement("time"); time.textContent = new Date(item.time).toLocaleTimeString([], {hour:"2-digit", minute:"2-digit"});
  div.append(strong,p,time); messages.append(div); messages.scrollTop = messages.scrollHeight;
}
function setMode(mode, partner="") {
  activeMode = mode; activePrivate = partner; messages.innerHTML = "";
  $("publicTab").classList.toggle("active", mode === "public");
  $("privateTab").classList.toggle("active", mode === "private");
  $("chatTitle").innerHTML = "";
  const title = document.createElement("div");
  title.textContent = mode === "public" ? "Public chat" : "Private chat with @" + partner;
  const sub = document.createElement("span");
  sub.textContent = mode === "public" ? "Messages are visible to everyone online." : "Only you and this guest receive these messages.";
  title.append(sub); $("chatTitle").append(title);
  $("messageInput").placeholder = mode === "public" ? "Write a public message..." : "Write a private message...";
  if (mode === "private") socket.emit("get_private_history", {with: partner});
}
$("joinForm").addEventListener("submit", e => {
  e.preventDefault();
  myName = $("guestName").value.trim(); myUsername = $("guestUsername").value.trim().toLowerCase();
  socket.emit("join", {name:myName, username:myUsername, wlw:$("wlw").value, identity:$("identity").value});
});
socket.on("joined", data => {
  joinPanel.classList.add("hidden"); chatPanel.classList.remove("hidden");
  myUsername = data.username; setMode("public");
  data.history.forEach(m => showMessage(m,"public"));
});
socket.on("join_error", d => alert(d.message));
socket.on("presence", data => {
  const list = $("guestList"); list.innerHTML = "";
  const guests = data.users.filter(u => u.username !== myUsername);
  $("onlineCount").textContent = data.users.length;
  guests.forEach(u => {
    const b = document.createElement("button"); b.className = "guest";
    const label = document.createElement("span"); label.textContent = u.name + "  @" + u.username;
    const dot = document.createElement("span"); dot.className = "dot";
    b.append(label,dot); b.addEventListener("click", () => {setMode("private",u.username); document.querySelectorAll(".guest").forEach(x=>x.classList.remove("selected")); b.classList.add("selected");});
    list.append(b);
  });
});
socket.on("public_message", item => { if(activeMode==="public") showMessage(item,"public"); });
socket.on("private_message", item => {
  const other = item.from === myUsername ? item.to : item.from;
  if(activeMode==="private" && activePrivate===other) showMessage(item,"private");
  else if(item.to===myUsername) $("privateTab").textContent = "Private inbox •";
});
socket.on("private_history", data => {
  if(activeMode==="private" && activePrivate===data.with) data.messages.forEach(m=>showMessage(m,"private"));
});
socket.on("private_error", d => alert(d.message));
socket.on("removed", d => {alert(d.message); location.reload();});
$("messageForm").addEventListener("submit", e => {
  e.preventDefault(); const message = $("messageInput").value.trim(); if(!message)return;
  if(activeMode==="public") socket.emit("public_message",{message});
  else socket.emit("private_message",{to:activePrivate,message});
  $("messageInput").value = "";
});
$("publicTab").addEventListener("click",()=>setMode("public"));
$("privateTab").addEventListener("click",()=>{const first=$("guestList").querySelector(".guest"); if(first) first.click(); else setMode("private","");});
$("devOpen").addEventListener("click",()=>{$("devDialog").showModal();});
$("devLoginBtn").addEventListener("click",async()=>{
  const r=await fetch("/api/dev-login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({password:$("devPassword").value})});
  if(!r.ok){$("devError").textContent="Incorrect password.";return;}
  $("devLogin").classList.add("hidden"); $("devDashboard").classList.remove("hidden"); loadDevUsers();
});
async function loadDevUsers(){
  const r=await fetch("/api/dev-users"); if(!r.ok)return; const d=await r.json(); const box=$("devGuestList");box.innerHTML="";
  d.users.forEach(u=>{const row=document.createElement("p");row.textContent=u.name+" @"+u.username+" ";
    const btn=document.createElement("button");btn.className="ghost";btn.textContent="Remove";btn.onclick=async()=>{await fetch("/api/dev-remove",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username:u.username})});loadDevUsers();};row.append(btn);box.append(row);});
}
$("devLogout").addEventListener("click",async()=>{await fetch("/api/dev-logout",{method:"POST"});$("devDashboard").classList.add("hidden");$("devLogin").classList.remove("hidden");});
