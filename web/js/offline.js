/* 离线 dump 文件/hex 载入 */
/* ================= 离线 dump ================= */
const fileInput = document.getElementById("fileInput");
const fileNameEl = document.getElementById("fileName");
const dumpMsgEl = document.getElementById("dumpMsg");
const hexInput = document.getElementById("hexInput");

function dumpMsg(text, cls){
  dumpMsgEl.textContent = text;
  dumpMsgEl.className = cls || "muted";
}

async function loadDumpFile(file){
  if(!file) return;
  fileNameEl.textContent = file.name + "（" + file.size + " 字节）";
  dumpMsg("读取中…");
  try{
    const buf = new Uint8Array(await file.arrayBuffer());
    if(buf.length < 1024){
      dumpMsg("文件只有 " + buf.length + " 字节，需要 1024 字节", "err");
      return;
    }
    const r = parseCard(Array.from(buf.slice(0,1024)));
    render(document.getElementById("result"), r);
    dumpMsg("解析成功：UID " + toHex(r.uid) + (buf.length > 1024 ? "（只取前 1024 字节）" : ""), "ok");
  }catch(e){
    dumpMsg("读取失败: " + e.message, "err");
  }
}

fileInput.addEventListener("change", ev => {
  loadDumpFile(ev.target.files[0]);
  ev.target.value = "";
});

/* 拖拽上传 */
const dz = document.getElementById("dropzone");
["dragenter","dragover"].forEach(name => dz.addEventListener(name, e => {
  e.preventDefault(); dz.classList.add("over");
}));
["dragleave","drop"].forEach(name => dz.addEventListener(name, e => {
  e.preventDefault(); dz.classList.remove("over");
}));
dz.addEventListener("drop", e => {
  const f = e.dataTransfer.files && e.dataTransfer.files[0];
  if(f) loadDumpFile(f);
});

document.getElementById("btnParseHex").addEventListener("click", () => {
  const bytes = fromHex(hexInput.value);
  if(bytes.length < 1024){
    dumpMsg("需要 1024 字节，当前 " + bytes.length + " 字节", "err");
    return;
  }
  try{
    const r = parseCard(bytes.slice(0,1024));
    render(document.getElementById("result"), r);
    dumpMsg("解析成功：UID " + toHex(r.uid), "ok");
  }catch(e){
    dumpMsg("解析失败: " + e.message, "err");
  }
});
hexInput.addEventListener("input", () => dumpMsg(""));

document.getElementById("btnClearDump").addEventListener("click", () => {
  hexInput.value = "";
  fileNameEl.textContent = "未选择文件（也可以把文件拖进来）";
  dumpMsg("");
  document.getElementById("result").innerHTML = "";
});

