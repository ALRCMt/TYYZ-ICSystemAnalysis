/* 安卓 USB OTG 外接 PN532 读卡器桥（可读可写，由 App 注入 window.AndroidUsb） */
/* ================= 外接读卡器（USB 串口） ================= */
const AndroidUsb = (typeof window !== "undefined" && window.AndroidUsb) ? window.AndroidUsb : null;
const btnUsbRead = document.getElementById("btnUsbRead");
const btnUsbConnect = document.getElementById("btnUsbConnect");
const btnUsbReadApp = document.getElementById("btnUsbReadApp");
const btnUsbDisconnect = document.getElementById("btnUsbDisconnect");
const usbMsgEl = document.getElementById("usbMsg");
const usbPillEl = document.getElementById("appUsbPill");
const appUsbCard = document.getElementById("appUsbCard");
const appHeaderStatus = document.getElementById("appHeaderStatus");
const appHeaderStatusText = document.getElementById("appHeaderStatusText");

let usbConnected = false;
let usbBusy = false;
let usbAvailable = false;
let usbFirmware = "";

/* 底部导航必须是 body 的直接子元素才能 fixed 在视口底部（顶栏的 backdrop-filter 会截获 fixed） */
if(document.documentElement.classList.contains("app-mode")){
  const navTabs = document.querySelector(".tabs");
  if(navTabs && navTabs.parentElement !== document.body) document.body.appendChild(navTabs);
}

function appModeOn(){
  return document.documentElement.classList.contains("app-mode");
}

function setUsbMsg(text, cls){
  if(!usbMsgEl) return;
  usbMsgEl.textContent = text || "";
  usbMsgEl.className = "app-card-msg" + (cls ? " " + cls : "");
}

function setUsbPill(text, cls){
  if(!usbPillEl) return;
  usbPillEl.textContent = text;
  usbPillEl.className = "app-pill" + (cls ? " " + cls : "");
}

function setAppHeader(text, cls){
  if(!appHeaderStatus) return;
  appHeaderStatus.className = "app-header-status" + (cls ? " " + cls : "");
  if(appHeaderStatusText) appHeaderStatusText.textContent = text;
}

function renderUsbUi(){
  if(btnUsbConnect){
    btnUsbConnect.classList.toggle("hidden", usbConnected);
    btnUsbConnect.disabled = usbBusy || !usbAvailable;
    btnUsbConnect.textContent = usbBusy && !usbConnected ? "连接中…" : "连接 USB 设备";
  }
  if(btnUsbReadApp){
    btnUsbReadApp.classList.toggle("hidden", !usbConnected);
    btnUsbReadApp.disabled = usbBusy;
    btnUsbReadApp.textContent = usbBusy && usbConnected ? "读取中…" : "读取卡片";
  }
  if(btnUsbDisconnect){
    btnUsbDisconnect.classList.toggle("hidden", !usbConnected);
    btnUsbDisconnect.disabled = usbBusy;
  }
  if(btnUsbRead) btnUsbRead.classList.toggle("hidden", !usbConnected || appModeOn());
  if(appUsbCard) appUsbCard.classList.toggle("is-connected", usbConnected);

  if(!usbAvailable){
    setUsbPill("不支持", "is-off");
    setAppHeader("USB 不可用");
  }else if(usbBusy){
    setUsbPill(usbConnected ? "读卡中" : "连接中", "is-busy");
    setAppHeader(usbConnected ? "USB 忙碌" : "正在连接…", "is-busy");
  }else if(usbConnected){
    setUsbPill("已连接", "is-on");
    setAppHeader("USB 已连接", "is-on");
  }else{
    setUsbPill("未连接", "");
    setAppHeader("USB 未连接");
  }
  syncUsbWriteUi();
}

function syncUsbWriteUi(){
  if(!appModeOn()) return;
  const writeBtn = document.getElementById("btnWriteCard");
  const hint = document.getElementById("appWriteHint");
  const meta = document.getElementById("writePanelMeta");
  if(writeBtn) writeBtn.disabled = !usbConnected;
  if(hint) hint.hidden = usbConnected;
  if(meta) meta.textContent = usbConnected ? "USB 已连接" : "需 USB 外接读卡器";
}
window.syncAndroidUsbWriteUi = syncUsbWriteUi;

function usbReadKeys(){
  const k8in = document.getElementById("k8").value.replace(/[^0-9a-fA-F]/g,"");
  const k9in = document.getElementById("k9").value.replace(/[^0-9a-fA-F]/g,"");
  let k8 = k8in.length === 12 ? fromHex(k8in) : null;
  let k9 = k9in.length === 12 ? fromHex(k9in) : null;
  if(!k8 && k9) k8 = xor6(k9, T1);
  if(!k9 && k8) k9 = xor6(k8, T1);
  return { k8: k8 ? toHexStr(k8) : "", k9: k9 ? toHexStr(k9) : "" };
}

/* ---------- 连接 / 断开 ---------- */
function connectUsb(){
  if(!AndroidUsb){ log("当前不是安卓 App 环境"); return; }
  if(usbBusy || usbConnected) return;
  usbBusy = true;
  renderUsbUi();
  setUsbMsg("正在连接 USB 设备，请在系统弹窗里允许…", "is-warn");
  log("正在连接 USB 外接读卡器…");
  try{
    AndroidUsb.connect();
  }catch(e){
    usbBusy = false;
    renderUsbUi();
    setUsbMsg("连接 USB 设备失败：" + e.message, "is-err");
    log("连接 USB 设备失败：" + e.message);
  }
}

function disconnectUsb(){
  if(!AndroidUsb || usbBusy || !usbConnected) return;
  usbBusy = true;
  renderUsbUi();
  try{
    AndroidUsb.disconnect();
  }catch(e){
    usbBusy = false;
    renderUsbUi();
    setUsbMsg("断开失败：" + e.message, "is-err");
  }
}

window.onAndroidUsbState = function(jsonStr){
  let res;
  try{ res = JSON.parse(jsonStr); }
  catch(e){
    usbBusy = false;
    usbConnected = false;
    renderUsbUi();
    setUsbMsg("USB 状态返回解析失败", "is-err");
    return;
  }
  usbBusy = false;
  if(res.error){
    usbConnected = false;
    usbFirmware = "";
    renderUsbUi();
    setUsbMsg(res.error, "is-err");
    log("外接读卡器连接失败：" + res.error);
    return;
  }
  if(res.connected){
    usbConnected = true;
    usbFirmware = res.firmware || "";
    renderUsbUi();
    setUsbMsg("已连接" + (res.firmware ? " · PN532 固件 " + res.firmware : ""), "is-ok");
    log("已连接 USB 外接读卡器" + (res.firmware ? "，固件 " + res.firmware : ""));
  }else{
    usbConnected = false;
    usbFirmware = "";
    renderUsbUi();
    setUsbMsg("已断开 USB 设备", "");
    log("已断开 USB 外接读卡器");
  }
};

/* ---------- 读卡 ---------- */
function readUsb(){
  if(!AndroidUsb){ log("当前不是安卓 App 环境"); return; }
  if(usbBusy) return;
  if(!usbConnected){
    setUsbMsg("请先连接 USB 设备", "is-err");
    return;
  }
  usbBusy = true;
  renderUsbUi();
  setUsbMsg("请把卡片放到外接读卡器上…", "is-warn");
  if(typeof edMsg === "function") edMsg("读卡中…");
  log("请把卡片放到外接读卡器上（USB OTG / PN532）…");
  try{
    AndroidUsb.startRead(JSON.stringify(usbReadKeys()));
  }catch(e){
    usbBusy = false;
    renderUsbUi();
    setUsbMsg("调用外接读卡器失败：" + e.message, "is-err");
    log("调用外接读卡器失败：" + e.message);
  }
}

window.onAndroidUsbResult = function(jsonStr){
  usbBusy = false;
  let res;
  try{ res = JSON.parse(jsonStr); }
  catch(e){
    renderUsbUi();
    setUsbMsg("外接读卡器返回数据解析失败", "is-err");
    log("外接读卡器返回数据解析失败");
    return;
  }
  if(res.error){
    renderUsbUi();
    setUsbMsg(res.error, "is-err");
    if(typeof edMsg === "function") edMsg("读卡失败：" + res.error, "err");
    log("外接读卡器读卡失败：" + res.error);
    return;
  }
  const bytes = new Uint8Array(1024);
  const blocks = res.blocks || {};
  for(const key of Object.keys(blocks)){
    const bi = parseInt(key, 10);
    const data = fromHex(blocks[key]);
    if(bi >= 0 && bi < 64 && data.length === 16) bytes.set(data, bi * 16);
  }
  const r = parseCard(Array.from(bytes));
  render(document.getElementById("result"), r);
  lastReadDump = new Uint8Array(bytes);
  document.documentElement.classList.add("has-reader-data");
  if(typeof renderReaderHex === "function") renderReaderHex();
  try{
    if(typeof edLoad === "function") edLoad(new Uint8Array(bytes), "外接读卡器.dump");
    if(typeof edMsg === "function") edMsg("已读取外接读卡器，卡片已载入编辑页");
  }catch(e){ log("载入编辑页失败：" + e.message); }
  const uidTxt = toHex(Array.from(bytes.slice(0,4)));
  renderUsbUi();
  setUsbMsg("读取完成：UID " + uidTxt + " · " + (res.readCount || 0) + " 块，已载入「写卡」页", "is-ok");
  if(appModeOn()){
    setTimeout(() => {
      const el = document.getElementById("result");
      if(el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 80);
  }
  const fw = res.firmware ? "，固件 " + res.firmware : "";
  log("外接读卡器读取完成：UID=" + uidTxt + "，读到 " + (res.readCount || 0) + " 块" + fw);
  (res.errors || []).forEach(x => log("  " + x));
};

/* ---------- 初始化 / 绑定 ---------- */
if(AndroidUsb){
  try{ usbAvailable = !!AndroidUsb.isAvailable(); }catch(e){ usbAvailable = false; }
  try{ usbConnected = !!(AndroidUsb.isConnected && AndroidUsb.isConnected()); }catch(e){ usbConnected = false; }
  renderUsbUi();
  if(!usbAvailable){
    setUsbMsg("本机不支持 USB Host / OTG", "is-err");
  }else if(usbConnected){
    setUsbMsg("已连接 USB 外接读卡器", "is-ok");
  }else{
    setUsbMsg("");
  }
  if(btnUsbConnect) btnUsbConnect.addEventListener("click", connectUsb);
  if(btnUsbReadApp) btnUsbReadApp.addEventListener("click", readUsb);
  if(btnUsbDisconnect) btnUsbDisconnect.addEventListener("click", disconnectUsb);
  if(btnUsbRead) btnUsbRead.addEventListener("click", readUsb);
} else if(document.documentElement.classList.contains("app-mode") && !window.IosBle) {
  // 只有手机 NFC、没有 USB 桥时，隐藏 USB 入口，只保留 NFC
  if(appUsbCard) appUsbCard.style.display = "none";
  setAppHeader("手机 NFC");
}

window.appUsbConnected = function(){ return usbConnected; };
