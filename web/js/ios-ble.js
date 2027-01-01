/* iOS App：BLE PN532 读卡器（只走蓝牙；iPhone 自带 NFC 不支持 MIFARE Classic）
   原生 CoreBluetooth 提供 window.IosBle.connect/disconnect/sendCommand，
   这里把它包装成 pn532.js 需要的 pn.cmd()，复用现有读卡/写卡逻辑。 */
(function(){
  const IosBridge = window.IosBle;
  if(!IosBridge) return;
  const appMode = document.documentElement.classList.contains("app-mode");
  if(!appMode) return;

  const card = document.getElementById("appUsbCard");
  const nfcCard = document.getElementById("appNfcCard");
  const headHint = document.querySelector(".app-reader-head span");
  const btnConnect = document.getElementById("btnUsbConnect");
  const btnRead = document.getElementById("btnUsbReadApp");
  const btnDisconnect = document.getElementById("btnUsbDisconnect");
  const msgEl = document.getElementById("usbMsg");
  const pillEl = document.getElementById("appUsbPill");
  const headerEl = document.getElementById("appHeaderStatus");
  const headerTextEl = document.getElementById("appHeaderStatusText");
  const writeBtn = document.getElementById("btnWriteCard");
  const writeHint = document.getElementById("appWriteHint");
  const writeMeta = document.getElementById("writePanelMeta");
  const hiddenReadBtn = document.getElementById("btnRead");

  let bleConnected = false;
  let bleConnecting = false;
  let bleReadBusy = false;
  let bleName = "";
  let seq = 0;
  const pending = new Map();

  function sleep(ms){ return new Promise(r => setTimeout(r, ms)); }

  function setMsg(text, cls){
    if(!msgEl) return;
    msgEl.textContent = text || "";
    msgEl.className = "app-card-msg" + (cls ? " " + cls : "");
  }

  function setPill(text, cls){
    if(!pillEl) return;
    pillEl.textContent = text;
    pillEl.className = "app-pill" + (cls ? " " + cls : "");
  }

  function setHeader(text, cls){
    if(!headerEl) return;
    headerEl.className = "app-header-status" + (cls ? " " + cls : "");
    if(headerTextEl) headerTextEl.textContent = text;
  }

  function syncWriteUi(){
    if(writeBtn) writeBtn.disabled = !bleConnected;
    if(writeHint){
      writeHint.hidden = bleConnected;
      writeHint.textContent = "写卡需要先在「读卡」页连接蓝牙读卡器。iPhone 自带 NFC 不支持 MIFARE Classic，本 App 只走蓝牙读卡器。";
    }
    if(writeMeta) writeMeta.textContent = bleConnected ? "蓝牙已连接" : "需蓝牙读卡器";
  }

  function renderUi(){
    if(btnConnect){
      btnConnect.classList.toggle("hidden", bleConnected);
      btnConnect.disabled = bleConnecting || bleReadBusy;
      btnConnect.textContent = bleConnecting ? "扫描/连接中…" : "连接蓝牙设备";
    }
    if(btnRead){
      btnRead.classList.toggle("hidden", !bleConnected);
      btnRead.disabled = bleReadBusy || bleConnecting;
      btnRead.textContent = bleReadBusy ? "读取中…" : "读取卡片";
    }
    if(btnDisconnect){
      btnDisconnect.classList.toggle("hidden", !bleConnected);
      btnDisconnect.disabled = bleReadBusy || bleConnecting;
    }
    if(card) card.classList.toggle("is-connected", bleConnected);
    if(bleConnecting){
      setPill("连接中", "is-busy");
      setHeader("蓝牙连接中…", "is-busy");
    }else if(bleReadBusy){
      setPill("读卡中", "is-busy");
      setHeader("蓝牙读卡中…", "is-busy");
    }else if(bleConnected){
      setPill("已连接", "is-on");
      setHeader("蓝牙已连接", "is-on");
    }else{
      setPill("未连接", "");
      setHeader("蓝牙未连接");
    }
    syncWriteUi();
  }

  /* ---------- 把 CoreBluetooth 命令包装成 pn.cmd（返回 D5 响应去掉命令字后的数据） ---------- */
  window.__iosBleCmdResult = function(id, ok, data){
    const item = pending.get(String(id));
    if(!item) return;
    pending.delete(String(id));
    clearTimeout(item.timer);
    if(ok) item.resolve(fromHex(String(data || "")));
    else item.reject(new Error(String(data || "蓝牙命令失败")));
  };

  function bleCmd(cmd, timeoutMs){
    return new Promise((resolve, reject) => {
      const id = String(++seq);
      const t = Math.max(Number(timeoutMs) || 2500, 2500);
      const timer = setTimeout(() => {
        if(pending.has(id)){
          pending.delete(id);
          reject(new Error("蓝牙命令超时"));
        }
      }, t + 2500);
      pending.set(id, { resolve, reject, timer });
      try{
        IosBridge.sendCommand(id, toHexStr(cmd), t);
      }catch(e){
        pending.delete(id);
        clearTimeout(timer);
        reject(e);
      }
    });
  }

  function makePn(){
    return { cmd: async (cmd, timeout) => await bleCmd(cmd, timeout) };
  }

  /* ---------- 状态回调 ---------- */
  window.onIosBleState = function(jsonStr){
    bleConnecting = false;
    let res;
    try{ res = JSON.parse(jsonStr); }
    catch(e){
      bleConnected = false;
      pn = null;
      renderUi();
      setMsg("蓝牙状态解析失败", "is-err");
      return;
    }
    if(res.error){
      bleConnected = false;
      pn = null;
      renderUi();
      setMsg(res.error, "is-err");
      log("蓝牙读卡器：" + res.error);
      return;
    }
    if(res.connected){
      bleConnected = true;
      bleName = res.name || "PN532 BLE";
      pn = makePn();
      renderUi();
      setMsg("已连接：" + bleName, "is-ok");
      log("已连接蓝牙读卡器：" + bleName);
      if(hiddenReadBtn) hiddenReadBtn.disabled = false;
    }else{
      bleConnected = false;
      bleName = "";
      pn = null;
      renderUi();
      setMsg("已断开蓝牙读卡器", "");
      log("已断开蓝牙读卡器");
    }
  };

  /* ---------- 按钮 ---------- */
  async function connectBle(){
    if(bleConnecting || bleConnected) return;
    bleConnecting = true;
    renderUi();
    setMsg("正在扫描蓝牙设备，请在列表里选择 PN532 读卡器…", "is-warn");
    try{
      IosBridge.connect();
    }catch(e){
      bleConnecting = false;
      renderUi();
      setMsg("调用蓝牙失败：" + e.message, "is-err");
    }
  }

  function disconnectBle(){
    if(!bleConnected || bleConnecting || bleReadBusy) return;
    try{ IosBridge.disconnect(); }catch(e){
      setMsg("断开失败：" + e.message, "is-err");
    }
  }

  async function readBle(){
    if(bleReadBusy || bleConnecting || !bleConnected || !pn) return;
    if(typeof busy !== "undefined" && busy) return;
    bleReadBusy = true;
    renderUi();
    setMsg("请把卡片放到蓝牙读卡器上…", "is-warn");
    try{
      if(hiddenReadBtn) hiddenReadBtn.disabled = false;
      edMsg("");
      hiddenReadBtn.click();
      await sleep(100);
      const t0 = Date.now();
      while((typeof busy !== "undefined" && busy) && Date.now() - t0 < 150000){
        await sleep(100);
      }
      const msg = (document.getElementById("editMsg")?.textContent || "").trim();
      if(typeof busy !== "undefined" && busy){
        setMsg("读卡超时，请重试", "is-err");
      }else if(!msg.startsWith("已读取")){
        setMsg(msg || "读卡失败", "is-err");
      }else{
        let uidTxt = "";
        try{ uidTxt = toHex(Array.from(lastReadDump.slice(0, 4))); }catch(e){}
        document.documentElement.classList.add("has-reader-data");
        if(typeof renderReaderHex === "function") renderReaderHex();
        setMsg("读取完成" + (uidTxt ? "：UID " + uidTxt : "") + "，已载入「写卡」页", "is-ok");
        setTimeout(() => {
          const el = document.getElementById("result");
          if(el) el.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 80);
      }
    }catch(e){
      setMsg("读卡失败：" + e.message, "is-err");
    }finally{
      bleReadBusy = false;
      renderUi();
    }
  }

  if(btnConnect) btnConnect.addEventListener("click", connectBle);
  if(btnRead) btnRead.addEventListener("click", readBle);
  if(btnDisconnect) btnDisconnect.addEventListener("click", disconnectBle);

  /* ---------- iOS 文案：只保留蓝牙入口 ---------- */
  if(nfcCard) nfcCard.style.display = "none";
  if(headHint) headHint.textContent = "蓝牙 PN532 读卡器";
  if(card){
    const ico = card.querySelector(".app-card-ico");
    if(ico) ico.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7l10 10-5 4V3l5 4L7 17"/></svg>';
    const h3 = card.querySelector(".app-card-titles h3");
    const p = card.querySelector(".app-card-titles p");
    const foot = card.querySelector(".app-card-foot");
    if(h3) h3.textContent = "蓝牙读卡器";
    if(p) p.textContent = "PN532 · BLE 串口 · 可读可写";
    if(foot) foot.textContent = "用蓝牙连接 PN532 BLE 读卡器（如 PCR532 Pro 蓝牙版 / HM-10 / HC-08）；连接后可读卡，并在「写卡」页写回实体卡。";
  }
  if(btnConnect) btnConnect.textContent = "连接蓝牙设备";
  const emptyHint = document.querySelector("#appEmpty > span:last-child");
  if(emptyHint) emptyHint.textContent = "连接蓝牙 PN532 读卡器开始读卡";
  if(writeHint) writeHint.textContent = "写卡需要先在「读卡」页连接蓝牙读卡器。iPhone 自带 NFC 不支持 MIFARE Classic，本 App 只走蓝牙读卡器。";
  if(writeMeta) writeMeta.textContent = "需蓝牙读卡器";
  setHeader("蓝牙未连接");
  setMsg("");
  renderUi();
})();
