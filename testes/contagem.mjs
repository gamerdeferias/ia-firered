// Confere o contador de visitas sem servidor: node testes/contagem.mjs
import { DatabaseSync } from "node:sqlite";
import { Contagem, diaDe, ehRobo } from "../site/src/contagem.js";

const db = new DatabaseSync(":memory:"), linhas = (t) => db.prepare(`SELECT * FROM ${t}`).all().length;
const c = new Contagem({ exec(q, ...v) { const r = db.prepare(q).all(...v); return { toArray: () => r }; } });
let falhas = 0; const certo = (nome, ok) => { console.log(ok ? "ok   " : "FALHA", nome); if (!ok) falhas++; };
const visitas = () => JSON.stringify(c.lista().map((v) => [v.dia, v.pessoas, v.aberturas]));

const s1 = c.sal("2026-12-30");
certo("o sal do dia não muda", c.sal("2026-12-30") === s1);
c.soma("2026-12-30", "ana", true); c.soma("2026-12-30", "ana", true); c.soma("2026-12-30", "ana", false); c.soma("2026-12-30", "bia", true);
certo("mesma pessoa conta uma vez; reconexão não é abertura", visitas() === '[["2026-12-30",2,3]]');
const s2 = c.sal("2026-12-31");
certo("no dia seguinte o sal é outro e os códigos somem", s2 !== s1 && linhas("sal") === 1 && linhas("hoje") === 0);
c.soma("2026-12-31", "caio", false);
certo("os totais antigos ficam", visitas() === '[["2026-12-31",1,0],["2026-12-30",2,3]]');
certo("o dia vira à meia-noite de Brasília", diaDe(new Date("2026-12-31T02:59:59Z")) === "2026-12-30" && diaDe(new Date("2026-12-31T03:00:00Z")) === "2026-12-31");
certo("robô não conta, navegador conta", ["", null, "Googlebot/2.1", "Mozilla/5.0 HeadlessChrome/140", "Python/3.12 websockets/15", "WhatsApp/2.2"].every(ehRobo) && !ehRobo("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Instagram 350") && !ehRobo("Mozilla/5.0 (Windows NT 10.0) Chrome/143"));
process.exit(falhas ? 1 : 0);
