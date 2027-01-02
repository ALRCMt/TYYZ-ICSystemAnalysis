/* 核心：常量、密钥推导、dump 解析、结果渲染 */
/* ================= 公共：密钥推导 / 解析 ================= */
const S4B = [0xA2,0x02,0x0B,0xC0,0x71,0x8D];
const T1 = [0x00,0x01,0x20,0x00,0x00,0x04];   // S9 = S8 ^ T1
const T2 = [0x60,0x84,0x2D,0x00,0x00,0x0C];   // KeyB = KeyA ^ T2

function deriveS123(uid){
  const [u0,u1,u2,u3]=uid;
  return [u1^0x1B, u3^0x93, u2^0x24, u3^0xEA, u1^0x26, u0^0x89];
}
function deriveS4A(uid){
  return [0x04, ...uid.map(b=>b^0xFF), 0x81];
}
function xor6(a,b){ return a.map((v,i)=>v^b[i]); }
function toHex(arr){ return Array.from(arr).map(b=>b.toString(16).toUpperCase().padStart(2,"0")).join(" "); }
function toHexStr(arr){ return Array.from(arr).map(b=>b.toString(16).toUpperCase().padStart(2,"0")).join(""); }
function fromHex(str){
  const s = String(str).replace(/[^0-9a-fA-F]/g,"");
  const out=[]; for(let i=0;i+1<s.length;i+=2) out.push(parseInt(s.substr(i,2),16));
  return out;
}
function crc16ccitt(bytes){
  let crc=0, poly=0x1021;
  for(const b of bytes){
    crc ^= (b<<8);
    for(let i=0;i<8;i++) crc = (crc & 0x8000) ? ((crc<<1)^poly)&0xFFFF : (crc<<1)&0xFFFF;
  }
  return crc & 0xFFFF;
}
function be16(b,i){ return (b[i]<<8)|b[i+1]; }
function le16(b,i){ return (b[i+1]<<8)|b[i]; }
function be32(b,i){ return ((b[i]<<24)>>>0)+(b[i+1]<<16)+(b[i+2]<<8)+b[i+3]; }
function hhmmss(b){
  const p=n=>String(n).padStart(2,"0");
  return `20${p(b[0])}-${p(b[1])}-${p(b[2])} ${p(b[3])}:${p(b[4])}:${p(b[5])}`;
}

/* 解析 1024 字节 dump */
function parseCard(d){
  const blk = (s,b)=> d.slice(s*64+b*16, s*64+b*16+16);
  const uid = d.slice(0,4);
  const r = { uid, info:{}, wallet:{}, w1:null, w2:null, keys:{} };

  // Sector 1
  const b40 = blk(1,0), b41 = blk(1,1), b42 = blk(1,2);
  r.info.flag = b40[0];
  r.info.cardno = (b40[1]<<16)|(b40[2]<<8)|b40[3];
  r.info.role   = b40[4];
  r.info.name = "";
  try{
    // 姓名区：S1 B4 字节 5–10 共 6 字节，最多 3 个汉字（11–12 为填充）
    r.info.name = new TextDecoder("gbk").decode(new Uint8Array(b40.slice(5,11))).replace(/\0/g,"").trim();
  }catch(e){}
  r.info.openDate = `20${String(b41[0]).padStart(2,"0")}-${String(b41[1]).padStart(2,"0")}-${String(b41[2]).padStart(2,"0")}`;
  r.info.state = b42[0];

  // Sector 2 / 3 钱包
  for(const s of [2,3]){
    const w0 = blk(s,0), w1 = blk(s,1), w2 = blk(s,2);
    r.wallet[s] = {
      cash: be32(w0, 0),
      balance: be32(w0,4),
      seq: be32(w0,8),
      time: hhmmss(w1),
      dayTotal: be16(w1,9),
      // 钱包记录 B2（Block 10 / 14）字节 7-8：新办卡/启用年月（YY MM）
      newCard: [w2[7], w2[8]],
    };
  }
  const newer = (r.wallet[2].seq > r.wallet[3].seq) ? 2 : 3;
  r.wallet.newerSector = newer;
  r.wallet.current = r.wallet[newer];
  r.wallet.older = r.wallet[newer===2?3:2];
  r.wallet.lastAmount = r.wallet.older.balance - r.wallet.current.balance;

  // 新办卡时间：取 Sector 2 / 3 的 B2（Block 10 / 14）字节 7-8（YY MM），优先最新记录所在扇区
  const ncValid = (a) => !!(a && a[0] > 0 && a[1] >= 1 && a[1] <= 12);
  const nc = ncValid(r.wallet.current.newCard) ? r.wallet.current.newCard
           : (ncValid(r.wallet.older.newCard) ? r.wallet.older.newCard : null);
  r.info.newCard = nc ? `20${String(nc[0]).padStart(2, "0")}-${String(nc[1]).padStart(2, "0")}` : "";

  // Sector 4 水控2
  const w2 = blk(4,0);
  const t0=w2[0], t1=w2[1], t5=w2[5], t10=w2[10], t13=w2[13], t15=w2[15];
  let xx=0; for(let i=1;i<15;i++) xx^=w2[i];
  const sm=(~(w2.slice(1,15).reduce((a,b)=>a+b,0)))&0xFF;
  r.w2Empty = w2.every(v=>v===0);
  r.w2 = {
    raw: w2,
    balance: le16(w2,2),
    b4: w2[4],
    b10: t10, b11: w2[11], b13: t13,
    ok: (t1===((w2[2]+w2[3]+w2[4])&0xFF)) && (t5===((~t1)&0xFF)) && (t0===xx) && (t15===sm),
  };

  // Sector 9 水控1
  const b37 = blk(9,1);
  if(b37[0]===0x10 && b37[1]===0xAC && b37[2]===0x0C && b37[3]===0xAF){
    const bal = be16(b37,4), crc = be16(b37,6);
    r.w1 = { raw:b37, balance: bal, crc, calc: crc16ccitt(b37.slice(4,6)) ^ 0x20F5,
             ok: crc === (crc16ccitt(b37.slice(4,6)) ^ 0x20F5),
             mirror: toHexStr(blk(9,2)) === toHexStr(b37) };
  }else{
    const blank = blk(9,0).every(v=>v===0) && b37.every(v=>v===0) && blk(9,2).every(v=>v===0);
    r.w1Reason = blank ? "empty" : "bad";
  }

  // 密钥
  const s1k = deriveS123(Array.from(uid));
  r.keys.s123 = s1k;
  r.keys.s4a = deriveS4A(Array.from(uid));
  r.keys.s4b = S4B;
  return r;
}

/* 复制文本（密钥等） */
function copyText(text, btn){
  const done = () => {
    if(!btn) return;
    const old = btn.textContent;
    btn.textContent = "已复制";
    btn.classList.add("copied");
    setTimeout(() => {
      btn.textContent = old;
      btn.classList.remove("copied");
    }, 1200);
  };
  const fallback = () => {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); done(); } catch(e) {}
    ta.remove();
  };
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(text).then(done).catch(fallback);
  }else{
    fallback();
  }
}

document.addEventListener("click", e => {
  const btn = e.target.closest("[data-copy]");
  if(!btn) return;
  e.preventDefault();
  copyText(btn.getAttribute("data-copy"), btn);
});

/* 最近两笔交易：读卡页与编辑页共用同一套独立面板 */
function txPanelHTML(r){
  const w = r.wallet.current, o = r.wallet.older;
  const olderSector = r.wallet.newerSector === 2 ? 3 : 2;
  return `<section class="panel tx">
    <div class="panel-head">
      <h2>最近两笔交易</h2>
      <span class="panel-meta">本次消费 <span class="num">${(r.wallet.lastAmount / 10).toFixed(1)}</span> 元</span>
    </div>
    <div class="table-shell">
      <table>
        <thead>
          <tr><th>记录</th><th>时间</th><th class="num">余额</th><th class="num">现金</th><th class="num">当日累计</th><th class="num">序号 B</th></tr>
        </thead>
        <tbody>
          <tr class="is-new">
            <td><span class="record is-new"><span class="sector">S${r.wallet.newerSector}</span><span class="tag">最新</span></span></td>
            <td><span class="mono">${w.time}</span></td>
            <td class="num"><span class="money">${(w.balance / 10).toFixed(1)}</span> 元</td>
            <td class="num"><span class="money">${(w.cash / 10).toFixed(1)}</span> 元</td>
            <td class="num"><span class="money">${(w.dayTotal / 10).toFixed(1)}</span> 元</td>
            <td class="num"><span class="mono">${w.seq}</span></td>
          </tr>
          <tr class="is-old">
            <td><span class="record"><span class="sector">S${olderSector}</span><span class="tag">旧</span></span></td>
            <td><span class="mono">${o.time}</span></td>
            <td class="num"><span class="money">${(o.balance / 10).toFixed(1)}</span> 元</td>
            <td class="num"><span class="money">${(o.cash / 10).toFixed(1)}</span> 元</td>
            <td class="num"><span class="money">${(o.dayTotal / 10).toFixed(1)}</span> 元</td>
            <td class="num"><span class="mono">${o.seq}</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>`;
}

/* 渲染结果：读卡页（hero + 交易）与编辑页紧凑预览 */
function render(el, r, opts){
  if(!el) return;
  const compact = !!(opts && opts.compact);
  const jiao = v => (v / 10).toFixed(1) + " 元";
  const hex2 = v => v.toString(16).toUpperCase().padStart(2, "0");
  const w = r.wallet.current, o = r.wallet.older;
  const total = w.balance + w.cash;
  const roleTxt = r.info.role === 0x09 ? "24级" : r.info.role === 0x0A ? "25级" : r.info.role === 0x0B ? "26级" : "0x" + r.info.role.toString(16).toUpperCase();
  const name = r.info.name || "(未解析姓名)";
  const uidTxt = toHex(r.uid);
  const w2state = r.w2Empty ? ["未初始化", ""] : (r.w2.ok ? ["校验通过", "ok"] : ["校验失败", "err"]);
  const w1state = r.w1 ? (r.w1.ok ? ["CRC 通过", "ok"] : ["CRC 失败", "err"]) : ["未读取", ""];
  const newCardTxt = r.info.newCard || "—";

  if(compact){
    el.innerHTML = `
      <div class="preview-id">
        <div>
          <div class="preview-name">${name}</div>
          <div class="preview-meta">卡号 <span class="mono">${r.info.cardno}</span> · ${roleTxt}</div>
        </div>
        <div class="preview-uid"><span>UID</span><code>${uidTxt}</code></div>
      </div>
      <div class="preview-rows">
        <div class="preview-row">
          <span class="p-label">消费钱包<span>S${r.wallet.newerSector}</span></span>
          <strong>${(total / 10).toFixed(2)}</strong><em>元</em>
          <span class="p-state">余额 ${jiao(w.balance)} · 现金 ${jiao(w.cash)}</span>
        </div>
        <div class="preview-row">
          <span class="p-label">水控2<span>S4</span></span>
          <strong>${(r.w2.balance / 100).toFixed(2)}</strong><em>元</em>
          <span class="p-state">${w2state[0]}</span>
        </div>
        <div class="preview-row">
          <span class="p-label">水控1<span>S9</span></span>
          <strong>${r.w1 ? (r.w1.balance / 100).toFixed(2) : "—"}</strong>${r.w1 ? '<em>元</em>' : ''}
          <span class="p-state">${w1state[0]}</span>
        </div>
      </div>
      <div class="preview-note">开卡 ${r.info.openDate} · 新办卡 ${newCardTxt}</div>`;

    /* 编辑页的最近两笔交易：独立面板，和读卡页共用 txPanelHTML，跟随字段修改实时刷新 */
    const txEl = document.getElementById("editTx");
    if(txEl) txEl.innerHTML = txPanelHTML(r);
    return;
  }

  let h = "";
  h += `<section class="panel hero">
    <div class="hero-head">
      <div class="hero-id">
        <h1 class="name">${name}</h1>
        <div class="hero-meta">卡号 <span class="mono">${r.info.cardno}</span><span class="dot">·</span>${roleTxt}</div>
      </div>
      <div class="uid-chip"><span class="uid-label">UID</span><span class="uid-value">${uidTxt}</span></div>
    </div>
    <dl class="meta-strip">
      <div><dt>开卡日期</dt><dd class="mono">${r.info.openDate}</dd></div>
      <div><dt>新办卡时间</dt><dd class="mono">${newCardTxt}</dd></div>
      <div><dt>状态字节</dt><dd class="mono">${hex2(r.info.state)}</dd></div>
      <div><dt>卡类型</dt><dd class="mono">0x${hex2(r.info.flag)}</dd></div>
    </dl>
    <div class="metrics">
      <div class="metric">
        <div class="metric-head"><span class="metric-label">消费钱包（卡机显示）</span><span class="badge">S${r.wallet.newerSector}</span></div>
        <div class="metric-value">${(total / 10).toFixed(2)}<span class="unit">元</span></div>
        <div class="metric-sub">主余额 ${jiao(w.balance)} · 现金 ${jiao(w.cash)}</div>
      </div>
      <div class="metric">
        <div class="metric-head"><span class="metric-label">水控2<span class="sector">Sector 4</span></span><span class="badge ${w2state[1]}">${w2state[0]}</span></div>
        <div class="metric-value">${(r.w2.balance / 100).toFixed(2)}<span class="unit">元</span></div>
        <div class="metric-sub" title="b4 交易次数；b10 写计数（十进制）；b11 0=初始/1=已使用；b13 下笔计数（十进制）">b4 ${r.w2.b4} · b10 ${r.w2.b10} · b11 ${r.w2.b11} · b13 ${r.w2.b13}</div>
      </div>
      <div class="metric">
        <div class="metric-head"><span class="metric-label">水控1<span class="sector">Sector 9</span></span><span class="badge ${w1state[1]}">${w1state[0]}</span></div>
        <div class="metric-value">${r.w1 ? (r.w1.balance / 100).toFixed(2) : "—"}${r.w1 ? '<span class="unit">元</span>' : ''}</div>
        <div class="metric-sub" title="CRC 存储值 / 计算值；B37 与 B38 为镜像块">${r.w1
          ? "CRC " + hex2((r.w1.crc >> 8) & 0xFF) + " " + hex2(r.w1.crc & 0xFF) + " / " + hex2((r.w1.calc >> 8) & 0xFF) + " " + hex2(r.w1.calc & 0xFF) + " · B37 " + (r.w1.mirror ? "=" : "≠") + " B38"
          : "需要 S8 / S9 密钥"}</div>
      </div>
    </div>
  </section>`;

  h += txPanelHTML(r);

  el.innerHTML = h;

  const keysEl = document.getElementById("uidKeys");
  if(keysEl){
    const keyRow = (keyName, arr) => {
      const hex = toHexStr(arr);
      return `<div class="key-row"><span class="key-name">${keyName}</span><code class="key-val">${hex}</code><button class="copy-btn" data-copy="${hex}">复制</button></div>`;
    };
    keysEl.innerHTML =
      keyRow("KeyA · Sector 1–3", r.keys.s123) +
      keyRow("KeyA · Sector 4", r.keys.s4a) +
      keyRow("KeyB · Sector 4", r.keys.s4b);
  }
}
