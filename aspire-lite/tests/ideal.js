process.argv[2] = process.argv[2];
const api = require(process.env.HOME + "/tests/run.js");
let bad = 0;
for (const p of api.PROBLEMS) for (const s of p.solutions) { const d = api.diagnose(s, p); if (!d.correct) { bad++; console.log("REFUSÉE", p.id, JSON.stringify(s), d.violated.map(x => x.c.id)); } }
console.log(`Solutions idéales : ${api.PROBLEMS.reduce((a, p) => a + p.solutions.length, 0) - bad} acceptées, ${bad} refusées. Contraintes : ${api.SYNTACTIC.length} syntaxiques + ${api.SEMANTIC.length} sémantiques. Problèmes : ${api.PROBLEMS.length}`);
