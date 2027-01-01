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
