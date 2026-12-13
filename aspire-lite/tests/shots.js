const { chromium } = require(process.env.HOME + "/tests/node_modules/playwright-core");
const file = "file://" + process.argv[2], out = process.argv[3];
const q = o => "#" + new URLSearchParams(o).toString();
const shots = [
  ["01-ecran-eleve-signal-erreur", { p: 6, s: "titre", f: "livre", w: "pays = 'Cameroun'", lvl: 2, go: 1 }],
  ["02-indice-detaille-apostrophes", { p: 4, s: "nom", f: "adherent", w: "ville = Douala", o: "nom", lvl: 4, go: 1 }],
  ["03-toutes-les-erreurs-modele", { p: 5, warm: 1, s: "titre, nom", f: "livre, auteur", w: "", lvl: 5, go: 1 }],
  ["04-autre-solution-acceptee", { p: 3, s: "titre, annee", f: "livre", w: "annee > 1999", o: "annee ASC", go: 1 }],
  ["05-jointure-trois-tables", { p: 10, warm: 1, s: "titre", f: "livre, emprunt, adherent", w: "livre.id_livre = emprunt.id_livre AND ville = 'Bafoussam'", lvl: 5, go: 1 }],
  ["06-between-accepte", { p: 9, s: "titre, annee", f: "livre", w: "annee BETWEEN 1990 AND 2010", o: "prix DESC", go: 1 }],
  ["07-hors-perimetre", { p: 4, s: "nom", f: "adherent", w: "ville = 'Douala' OR ville = 'Yaoundé'", o: "nom", go: 1 }],
  ["08-choix-du-systeme", { p: 1, warm: 1 }, async pg => { await pg.click("text=Choix du système"); }],
  ["09-auteur-ontologie", { p: 1, tab: "author" }],
  ["10-auteur-contraintes", { p: 1, tab: "author" }, async pg => { await pg.click("text=Générer les contraintes syntaxiques"); await pg.locator("#constraints-table").scrollIntoViewIfNeeded(); await pg.evaluate(() => document.querySelector("#constraints-table").closest(".card").scrollIntoView()); }],
  ["11-espace-enseignant", { p: 1, warm: 1, tab: "teacher" }],
];
(async () => {
  const b = await chromium.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox"] });
  const errors = [];
  for (const [name, h, act] of shots) {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    const pg = await ctx.newPage();
    pg.on("pageerror", e => errors.push(name + ": " + e.message));
    pg.on("console", m => m.type() === "error" && errors.push(name + ": " + m.text()));
    await pg.goto(file + q(h));
    if (act) await act(pg);
    await pg.waitForTimeout(150);
    await pg.screenshot({ path: `${out}/${name}.png` });
    if (name === "10-auteur-contraintes") await pg.screenshot({ path: `${out}/10b-auteur-contraintes-pleine-page.png`, fullPage: true });
    await ctx.close();
  }
  await b.close();
  console.log(errors.length ? errors.join("\n") : "aucune erreur JS");
})();
