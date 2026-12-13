// Extrait le moteur du HTML et l'exécute dans Node avec un localStorage factice
const fs = require("fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const eng = html.match(/<script id="engine">([\s\S]*?)<\/script>/)[1];
global.localStorage = { getItem: () => null, setItem: () => {} };
const api = new Function(eng + "; return { diagnose, PROBLEMS, parseAnswer, SYNTACTIC, SEMANTIC, typeof precheck==='function'?precheck:null };".replace("typeof precheck==='function'?precheck:null", "precheck: typeof precheck==='function'?precheck:null"))();
module.exports = api;
if (require.main === module) {
  const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
  let fail = 0;
  for (const [pid, a, expectOk, note] of cases) {
    const p = api.PROBLEMS.find(x => x.id === pid);
    const full = { select: "", from: "", where: "", order: "", ...a };
    const pre = api.precheck ? api.precheck(full) : [];
    let ok, info;
    if (pre.length) { ok = "unsupported"; info = pre.join(" | "); }
    else { const d = api.diagnose(full, p); ok = d.correct; info = d.violated.map(x => x.c.id + ": " + x.r.erreurs.join(" / ")).join(" || "); }
    const pass = ok === expectOk;
    if (!pass) fail++;
    console.log(`${pass ? "OK  " : "FAIL"} P${pid} attendu=${expectOk} obtenu=${ok}  ${note || ""}\n      ${info}`);
  }
  console.log(`\n${cases.length - fail}/${cases.length} cas conformes`);
}
