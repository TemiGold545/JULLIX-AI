const $ = (id) => document.getElementById(id);
const messagesEl = $("messages"), welcomeEl = $("welcome"), input = $("promptInput");
let currentMessages = [];
let conversations = JSON.parse(localStorage.getItem("jullix_conversations") || "[]");
let busy = false;

function toast(message){const el=$("toast");el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
function saveConversation(){
  if(!currentMessages.length)return;
  const first=currentMessages.find(m=>m.role==="user")?.content||"New conversation";
  const item={id:Date.now(),title:first.slice(0,42),messages:currentMessages};
  conversations.unshift(item);conversations=conversations.slice(0,30);
  localStorage.setItem("jullix_conversations",JSON.stringify(conversations));renderHistory();
}
function renderHistory(){
  $("historyList").innerHTML="";
  conversations.slice(0,12).forEach(c=>{const b=document.createElement("button");b.className="history-item";b.textContent="◦  "+c.title;b.onclick=()=>loadConversation(c.id);$("historyList").appendChild(b)});
}
function loadConversation(id){
  const c=conversations.find(x=>x.id===id);if(!c)return;
  currentMessages=JSON.parse(JSON.stringify(c.messages));messagesEl.innerHTML="";
  currentMessages.forEach(m=>renderMessage(m.role,m.content));welcomeEl.style.display="none";$("sidebar").classList.remove("open");
}
function renderMessage(role,content){
  const row=document.createElement("div");row.className="message "+(role==="user"?"user":"assistant");
  const avatar=document.createElement("div");avatar.className="message-avatar";avatar.textContent=role==="user"?"Y":"J";
  const bubble=document.createElement("div");bubble.className="bubble";bubble.textContent=content;
  row.append(avatar,bubble);messagesEl.appendChild(row);row.scrollIntoView({behavior:"smooth",block:"nearest"});
}
function newChat(){if(currentMessages.length)saveConversation();currentMessages=[];messagesEl.innerHTML="";welcomeEl.style.display="block";input.value="";input.focus()}
async function sendMessage(text){
  text=text.trim();if(!text||busy)return;
  busy=true;$("sendBtn").disabled=true;welcomeEl.style.display="none";
  currentMessages.push({role:"user",content:text});renderMessage("user",text);input.value="";input.style.height="auto";
  const typing=document.createElement("div");typing.className="typing";typing.textContent="Jullix is thinking…";messagesEl.appendChild(typing);
  try{
    const response=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({messages:currentMessages})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"The assistant could not respond.");
    const reply=data.reply||"I couldn't create a response. Please try again.";
    currentMessages.push({role:"assistant",content:reply});typing.remove();renderMessage("assistant",reply);
    localStorage.setItem("jullix_current",JSON.stringify(currentMessages));
  }catch(err){typing.remove();const msg=err.message.includes("Failed to fetch")?"I can't reach the Jullix server yet. Check that the backend is running and connected.":err.message;renderMessage("assistant",msg);toast("Message not sent");}
  finally{busy=false;$("sendBtn").disabled=false;input.focus()}
}
$("chatForm").addEventListener("submit",e=>{e.preventDefault();sendMessage(input.value)});
input.addEventListener("input",()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,150)+"px"});
input.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();$("chatForm").requestSubmit()}});
$("newChatBtn").onclick=newChat;$("homeBtn").onclick=newChat;$("historyBtn").onclick=()=>$("historyList").scrollIntoView({behavior:"smooth"});
$("clearBtn").onclick=()=>{if(currentMessages.length){saveConversation();currentMessages=[];messagesEl.innerHTML="";welcomeEl.style.display="block";toast("Current chat cleared")}};
$("menuBtn").onclick=()=>$("sidebar").classList.toggle("open");
document.querySelectorAll(".suggestion").forEach(b=>b.addEventListener("click",()=>sendMessage(b.dataset.prompt)));
$("voiceBtn").onclick=()=>{
  const SpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SpeechRecognition){toast("Voice input is not supported in this browser.");return}
  const recognition=new SpeechRecognition();recognition.lang="en-NG";recognition.interimResults=false;
  recognition.onresult=e=>{input.value=e.results[0][0].transcript;input.focus()};
  recognition.onerror=()=>toast("Voice input could not start.");recognition.start();
};
if("serviceWorker" in navigator)window.addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{}));
renderHistory();
