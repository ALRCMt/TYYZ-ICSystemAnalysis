/* 手机 App 打开 dump：iOS 原生文件选择 / 两个平台的「用 Lemont 打开」回调 */
(function(){
  function openDump(name, hex){
    try{
      const bytes = fromHex(hex || "");
      if(bytes.length < 1024) throw new Error("需要 1024 字节，当前 " + bytes.length);
      const editTab = document.querySelector('.tab[data-tab="edit"]');
      if(editTab) editTab.click();
      edLoad(new Uint8Array(bytes.slice(0, 1024)), name || "dump.dump");
      edMsg("已载入：" + (name || "dump.dump"));
      window.scrollTo(0, 0);
      log("已打开 dump：" + (name || "dump.dump"));
    }catch(e){
      if(typeof edMsg === "function") edMsg("载入失败：" + e.message, "err");
      log("打开 dump 失败：" + e.message);
    }
  }
  window.onPhoneDumpOpened = openDump;
  window.onPhoneFileError = function(msg){
    if(typeof edMsg === "function") edMsg("载入失败：" + msg, "err");
    log("打开 dump 失败：" + msg);
  };

  /* 手机 App 下载 dump：WebView 不能可靠处理 blob 下载，改走原生「另存为 / 存储到文件」 */
  function bytesToHex(bytes){
    return Array.from(bytes || []).map(b => (b & 0xFF).toString(16).toUpperCase().padStart(2,"0")).join("");
  }
  function safeSaveName(name){
    let s = String(name || "").replace(/[\\/:*?"<>|]/g, "_").trim();
    if(!s) s = "dump.dump";
    if(!/\.(dump|bin)$/i.test(s)) s += ".dump";
    return s;
  }
  window.savePhoneDump = function(name, bytes, source){
    if(!bytes || !bytes.length) return false;
    const safeName = safeSaveName(name);
    const hex = bytesToHex(bytes);
    window.__phoneSaveSource = source || "edit";
    try{
      if(window.IosFile && typeof window.IosFile.saveDump === "function"){
        window.IosFile.saveDump(safeName, hex);
        return true;
      }
      if(window.AndroidFile && typeof window.AndroidFile.saveDump === "function"){
        window.AndroidFile.saveDump(safeName, hex);
        return true;
      }
    }catch(e){
      window.onPhoneFileSaveError(e.message || String(e));
      return true;
    }
    return false;
  };
  window.onPhoneFileSaved = function(name){
    const src = window.__phoneSaveSource || "edit";
    if(src === "read"){
      if(typeof log === "function") log("已保存 dump：" + name);
    }else{
      if(typeof edMsg === "function") edMsg("已保存：" + name, "ok");
    }
  };
  window.onPhoneFileSaveError = function(msg){
    const src = window.__phoneSaveSource || "edit";
    if(src === "read"){
      if(typeof log === "function") log("保存 dump 失败：" + msg);
    }else{
      if(typeof edMsg === "function") edMsg("保存失败：" + msg, "err");
    }
  };
  window.onPhoneFileSaveCancelled = function(){
    const src = window.__phoneSaveSource || "edit";
    if(src === "read"){
      if(typeof log === "function") log("已取消保存");
    }else{
      if(typeof edMsg === "function") edMsg("已取消保存");
    }
  };

  /* iOS：<label for="editFile"> 在 WKWebView 里不能可靠唤起文件选择，改走原生 UIDocumentPicker */
  const IosFile = window.IosFile || null;
  if(IosFile){
    const label = document.querySelector('label[for="editFile"]');
    if(label){
      label.addEventListener("click", function(ev){
        ev.preventDefault();
        ev.stopPropagation();
        try{ IosFile.pickDump(); }
        catch(e){ window.onPhoneFileError(e.message || String(e)); }
      }, true);
    }
  }
})();
