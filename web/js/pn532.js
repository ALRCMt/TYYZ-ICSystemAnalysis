/* PN532 串口协议（Web Serial） */
/* ================= PN532 + Web Serial ================= */
const logEl = document.getElementById("log");
const logPreviewEl = document.getElementById("logPreview");
const logRecent = [];
function log(msg){
  const t = new Date().toLocaleTimeString();
  if(logEl){
    logEl.textContent += `[${t}] ${msg}\n`;
    logEl.scrollTop = logEl.scrollHeight;
  }
  logRecent.push(String(msg));
  if(logRecent.length > 2) logRecent.shift();
  if(logPreviewEl) logPreviewEl.textContent = logRecent.join("  /  ");
}

function buildFrame(cmd){
  const len = cmd.length + 1;
  const lcs = (0x100 - (len & 0xFF)) & 0xFF;
  const body = [0xD4, ...cmd];
  let sum = 0; for(const b of body) sum = (sum+b)&0xFF;
  const dcs = (0x100 - sum) & 0xFF;
  return new Uint8Array([0x00,0x00,0xFF,len,lcs,...body,dcs,0x00]);
}

class Pn532 {
  constructor(port, baud){ this.port=port; this.baud=baud; this.buf=[]; this.reader=null; this.writer=null; }
  async open(){
    await this.port.open({ baudRate: this.baud });
    this.reader = this.port.readable.getReader();
    this.writer = this.port.writable.getWriter();
  }
  async close(){
    try{ if(this.reader) await this.reader.cancel(); }catch(e){}
    try{ if(this.reader) this.reader.releaseLock(); }catch(e){}
    try{ if(this.writer) this.writer.releaseLock(); }catch(e){}
    this.reader=null; this.writer=null;
    try{ await this.port.close(); }catch(e){}
  }
  async writeBytes(arr){ await this.writer.write(new Uint8Array(arr)); }
  _parse(){
    let i = 0;
    while(i+2 < this.buf.length && !(this.buf[i]===0x00 && this.buf[i+1]===0x00 && this.buf[i+2]===0xFF)) i++;
    if(i>0) this.buf.splice(0,i);
    if(this.buf.length < 6) return null;
    const len = this.buf[3];
    if(len === 0 && this.buf[4] === 0xFF){ this.buf.splice(0,6); return { ack:true }; }
    const total = 7 + len;
    if(this.buf.length < total) return null;
    const frame = this.buf.splice(0,total);
    const body = frame.slice(5, 5+len);
    return { tfi: body[0], cmd: body[1], data: Array.from(body.slice(2)) };
  }
  async _chunk(ms){
    return Promise.race([ this.reader.read(), new Promise(res=>setTimeout(()=>res(null), ms)) ]);
  }
  async readFrame(timeout=1500){
    const deadline = Date.now()+timeout;
    while(Date.now() < deadline){
      const f = this._parse(); if(f) return f;
      const r = await this._chunk(Math.max(30, deadline-Date.now()));
      if(r === null) continue;
      if(r.done) throw new Error("串口已关闭");
      for(const b of (r.value||[])) this.buf.push(b);
    }
    throw new Error("等待 PN532 响应超时");
  }
  async drain(ms=100){
    const deadline = Date.now()+ms;
    while(Date.now() < deadline){
      const r = await this._chunk(20);
      if(r && r.value) for(const b of r.value) this.buf.push(b);
      this._parse();
    }
    this.buf.length = 0;
  }
  async cmd(cmd, timeout=1500){
    await this.writeBytes(buildFrame(cmd));
    while(true){
      const f = await this.readFrame(timeout);
      if(f.ack) continue;
      if(f.cmd === cmd[0]+1) return f.data;
    }
  }
}

/* PN532 的 UART 首次上电处于 LowVBat：只发 0x55 唤醒还不够；
 * libnfc 的做法是发 16 字节唤醒前导（55 55 + 14×00），再发 SAMConfiguration(mode=normal)，
 * 芯片才会退出低功耗进入正常模式。这就是“第一次插上电脑网页死活连不上、跑过 nfc-list 后才行”的根因。 */
async function hardReset(p){
  const wake = new Uint8Array(16); wake[0] = 0x55; wake[1] = 0x55;
  for(let k = 0; k < 2; k++){
    try{
      // 关键：唤醒前导和 SAMConfiguration 必须紧挨着发（libnfc/dotnet 都是连续写或拼成一包）。
      // 中间多等几十毫秒，处于 LowVBat 的 PN532 就会错过唤醒窗口，表现为只唤醒不响应。
      const sam = buildFrame([0x14, 0x01]);   // SAMConfiguration: normal mode
      const buf = new Uint8Array(wake.length + sam.length);
      buf.set(wake, 0); buf.set(sam, wake.length);
      await p.writeBytes(buf);
      const deadline = Date.now() + 1000;
      while(Date.now() < deadline){
        const f = await p.readFrame(Math.max(40, deadline - Date.now()));
        if(f.ack) continue;
        if(f.cmd === 0x15){
          if(typeof log === "function") log("PN532 唤醒成功（0x55 唤醒 + SAMConfiguration）");
          return true;
        }
      }
      throw new Error("SAM 无响应");
    }catch(e){
      try{ await p.drain(80); }catch(_){}
      await new Promise(r => setTimeout(r, 80));
    }
  }
  if(typeof log === "function") log("PN532 唤醒 + SAMConfiguration 无应答，继续尝试读取固件…");
  return false;
}
async function slowWake(p){
  const seq = new Uint8Array(16); seq[0] = 0x55; seq[1] = 0x55;
  for(const b of seq){ await p.writeBytes([b]); await new Promise(r=>setTimeout(r,2)); }
  await new Promise(r=>setTimeout(r,120));
  try{
    await p.cmd([0x14, 0x01], 900);
    if(typeof log === "function") log("PN532 慢唤醒 + SAMConfiguration 成功");
  }catch(e){}
}

/* 打开串口（带 DTR/RTS、唤醒方式） */
async function openPn(p, baud, opts){
  opts = opts || {};
  const inst = new Pn532(p, baud);
  try{
    await inst.open();
  }catch(e){
    if(/already open/i.test(String(e.message))){
      try{ await p.close(); }catch(_){}
      await new Promise(r=>setTimeout(r,300));
      await inst.open();
    }else throw e;
  }
  if(p.setSignals){
    try{ await p.setSignals({ dataTerminalReady: !!opts.dtr, requestToSend: !!opts.rts }); }catch(e){}
  }
  if(opts.wake === "slow"){
    await new Promise(r=>setTimeout(r, 120));
    await slowWake(inst);
  }else if(opts.wake){
    // 首次插入的 LowVBat 唤醒要尽快发，不能先等 450ms
    await new Promise(r=>setTimeout(r, 40));
    await hardReset(inst);
  }else{
    await new Promise(r=>setTimeout(r, 450));
  }
  return inst;
}

async function listPassive(p){
  const d = await p.cmd([0x4A,0x01,0x00], 900);
  // cmd() 去掉 D5 4B 后：d[0]=NbTg d[1]=Tg d[2..3]=SENS_RES d[4]=SEL_RES d[5]=UIDLen d[6..]=UID
  if(!d || d[0] === 0) return null;
  const uidLen = d[5];
  return { tg: d[1], atqa:[d[2],d[3]], sak: d[4], uid: d.slice(6, 6+uidLen) };
}

async function exchange(p, tg, data){
  const d = await p.cmd([0x40, tg, ...data], 2500);
  return { status: d[0], data: d.slice(1) };
}
async function authKeyA(p, tg, block, key, uid){
  const r = await exchange(p, tg, [0x60, block, ...key, ...uid]);
  return r.status === 0x00;
}
async function readBlock(p, tg, block){
  const r = await exchange(p, tg, [0x30, block]);
  if(r.status !== 0x00 || r.data.length < 16){
    throw new Error("读块 " + block + " 失败 status=0x" + (r.status||0).toString(16));
  }
  return r.data.slice(0,16);
}

async function authKeyB(p, tg, block, key, uid){
  const r = await exchange(p, tg, [0x61, block, ...key, ...uid]);
  return r.status === 0x00;
}

async function writeBlockEx(p, tg, block, data){
  const r = await exchange(p, tg, [0xA0, block, ...data]);
  return { ok: r.status === 0x00, status: r.status };
}
async function writeBlock(p, tg, block, data){
  return (await writeBlockEx(p, tg, block, data)).ok;
}
