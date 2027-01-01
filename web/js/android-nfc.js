/* 安卓手机 NFC 桥（只读，由 App 注入 window.AndroidNfc） */
/* ================= 安卓手机 NFC（只读，由 App 注入） ================= */
const AndroidNfc = (typeof window !== "undefined" && window.AndroidNfc) ? window.AndroidNfc : null;
const btnNfcRead = document.getElementById("btnNfcRead");
const btnNfcReadApp = document.getElementById("btnNfcReadApp");
const nfcMsgEl = document.getElementById("nfcMsg");
const nfcPillEl = document.getElementById("appNfcPill");
let nfcReading = false;

function setNfcMsg(text, cls){
  if(!nfcMsgEl) return;
  nfcMsgEl.textContent = text || "";
  nfcMsgEl.className = "app-card-msg" + (cls ? " " + cls : "");
}

function setNfcPill(text, cls){
  if(!nfcPillEl) return;
  nfcPillEl.textContent = text;
  nfcPillEl.className = "app-pill" + (cls ? " " + cls : "");
}

function nfcAvailable(){
  try{ return !!(AndroidNfc && AndroidNfc.isAvailable()); }catch(e){ return false; }
}

function refreshNfcState(){
  if(!AndroidNfc) return;
  const avail = nfcAvailable();
  setNfcPill(avail ? "已开启" : "未开启", avail ? "is-on" : "is-off");
  if(!avail && !nfcReading) setNfcMsg("手机 NFC 未开启或本机不支持", "is-warn");
}

if(AndroidNfc && btnNfcRead){
  btnNfcRead.classList.remove("hidden");
}

if(AndroidNfc){
  refreshNfcState();
  if(btnNfcRead) btnNfcRead.addEventListener("click", () => startNfcRead("手机 NFC"));
  if(btnNfcReadApp) btnNfcReadApp.addEventListener("click", () => startNfcRead("手机 NFC"));
}

function startNfcRead(source){
  if(!AndroidNfc){ log("当前不是安卓 App 环境"); return; }
  if(nfcReading) return;
  if(!nfcAvailable()){
    setNfcPill("未开启", "is-off");
    setNfcMsg("手机 NFC 未开启或本机不支持", "is-err");
    log("手机 NFC 不可用或未开启");
    return;
  }
  const k8 = document.getElementById("k8").value.replace(/[^0-9a-fA-F]/g,"");
  const k9 = document.getElementById("k9").value.replace(/[^0-9a-fA-F]/g,"");
  nfcReading = true;
  if(btnNfcRead) btnNfcRead.disabled = true;
  if(btnNfcReadApp) btnNfcReadApp.disabled = true;
  setNfcPill("等待贴卡", "is-busy");
  setNfcMsg("请把卡片贴到手机 NFC 感应区…", "is-warn");
  log("请把卡片贴到手机 NFC 感应区…");
  try{
    AndroidNfc.startRead(JSON.stringify({ k8: k8, k9: k9 }));
  }catch(e){
    nfcReading = false;
    if(btnNfcRead) btnNfcRead.disabled = false;
    if(btnNfcReadApp) btnNfcReadApp.disabled = false;
    setNfcPill("未开启", "is-off");
    setNfcMsg("调用手机 NFC 失败：" + e.message, "is-err");
    log("调用手机 NFC 失败：" + e.message);
  }
}

window.onAndroidNfcResult = function(jsonStr){
  nfcReading = false;
  let res;
  try{ res = JSON.parse(jsonStr); }
  catch(e){
    log("手机 NFC 返回数据解析失败");
    if(btnNfcRead) btnNfcRead.disabled = false;
    if(btnNfcReadApp) btnNfcReadApp.disabled = false;
    setNfcPill("已开启", "is-on");
    setNfcMsg("返回数据解析失败", "is-err");
    return;
  }
  if(res.error){
    log("手机 NFC 读卡失败：" + res.error);
    if(btnNfcRead) btnNfcRead.disabled = false;
    if(btnNfcReadApp) btnNfcReadApp.disabled = false;
    setNfcPill("已开启", "is-on");
    setNfcMsg(res.error, "is-err");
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
    if(typeof edLoad === "function") edLoad(new Uint8Array(bytes), "手机NFC.dump");
    if(typeof edMsg === "function") edMsg("已读取手机 NFC，卡片已载入编辑页");
  }catch(e){ log("载入编辑页失败：" + e.message); }
  const uidTxt = toHex(Array.from(bytes.slice(0,4)));
  log("手机 NFC 读取完成：UID=" + uidTxt + "，读到 " + (res.readCount || 0) + " 块");
  (res.errors || []).forEach(x => log("  " + x));
  setNfcPill("已开启", "is-on");
  setNfcMsg("读取完成：UID " + uidTxt + " · " + (res.readCount || 0) + " 块，已载入「写卡」页", "is-ok");
  if(document.documentElement.classList.contains("app-mode")){
    setTimeout(() => {
      const el = document.getElementById("result");
      if(el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 80);
  }
  if(btnNfcRead) btnNfcRead.disabled = false;
  if(btnNfcReadApp) btnNfcReadApp.disabled = false;
};
