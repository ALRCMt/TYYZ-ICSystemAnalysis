// SM4 batch engine: reads sm4_jobs.json, writes sm4_results.json
// job: {key: hex16, mode:'ecb'|'cbc'|'cfb', dir:'E'|'D', pts:[hex16,...], keys?:[hex16...]}
// if keys present, card i uses keys[i]
const fs = require('fs');
const crypto = require('crypto');
const HERE = __dirname;
const jobs = JSON.parse(fs.readFileSync(HERE + '/sm4_jobs.json', 'utf8'));
const out = [];
for (const j of jobs) {
  const alg = 'sm4-' + j.mode;
  const iv = Buffer.alloc(16, 0);
  const res = [];
  const n = j.pts.length;
  for (let i = 0; i < n; i++) {
    const keyHex = j.keys ? j.keys[i] : j.key;
    const key = Buffer.from(keyHex, 'hex');
    const ctx = j.dir === 'E' ? crypto.createCipheriv(alg, key, j.mode === 'ecb' ? null : iv)
                              : crypto.createDecipheriv(alg, key, j.mode === 'ecb' ? null : iv);
    ctx.setAutoPadding(false);
    const c = Buffer.concat([ctx.update(Buffer.from(j.pts[i], 'hex')), ctx.final()]);
    res.push(c.toString('hex').toUpperCase());
  }
  out.push(res);
}
fs.writeFileSync(HERE + '/sm4_results.json', JSON.stringify(out));
console.log('sm4 jobs done:', jobs.length);
