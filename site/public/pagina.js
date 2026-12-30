// A página: recebe a transmissão, toca os quadros no tempo certo e preenche o painel. Só recebe; a única coisa que manda é um "oi", para saber se a conexão ainda vive.
import { Decodificador, RGBA, BOTOES, L, A, N, CHAVE } from "./decodifica.js";
import { DESENHOS, NOMES } from "./insignias.js";

const CODIGO = "https://github.com/gamerdeferias/ia-firered";   // endereço do repositório no GitHub; vazio = não mostra o link
const ANTIGO = !("DecompressionStream" in window);              // sem isto não dá para abrir a imagem que chega
const FOLGA = 250, ATRASO_MAX = 2500, SEM_SINAL = 9000, RESPOSTA = 10e3;      // milissegundos

const $ = (id) => document.getElementById(id);
const ctx = $("tela").getContext("2d", { alpha: false }), imagem = ctx.createImageData(L, A), pixels = new Uint32Array(imagem.data.buffer);
const botoes = Object.fromEntries([...document.querySelectorAll("[data-b]")].map((e) => [e.dataset.b, e]));

let ws, dec, fila = [], linha = 0, desloc = null, ultima = 0, noar = null, ouvi = 0, perguntei = 0, painel = null, segBase = 0, segQuando = 0, tentativas = 0, ordem = Promise.resolve(), escondida = 0, volta = "";

/* ---------- conexão ---------- */
function conectar() {
  clearTimeout(conectar.t);
  const meu = ws = new WebSocket(location.href.replace(/^http/, "ws").replace(/[#?].*$/, "").replace(/[^/]*$/, "") + "assistir" + volta);
  meu.binaryType = "arraybuffer"; dec = new Decodificador(); fila = []; desloc = null; ordem = Promise.resolve(); noar = null; ouvi = performance.now(); perguntei = 0;
  meu.onmessage = ({ data }) => {
    if (meu !== ws) return;
    ouvi = performance.now(); perguntei = 0;
    if (data === "oi") return;
    if (typeof data === "string") return recado(JSON.parse(data));
    ultima = performance.now(); const meuDec = dec;
    ordem = ordem.then(() => meuDec.mensagem(data)).then((m) => { if (m && meu === ws) { tentativas = 0; receber(m); } }).catch(() => meu.close());
  };
  meu.onopen = () => { volta = "?volta"; };                         // daqui em diante é a mesma visita se reconectando
  meu.onclose = () => { if (meu === ws) caiu(); };
  estado();
}
function caiu() {
  const w = ws; ws = null; noar = null; w?.close(); $("gente").textContent = "";
  if (!document.hidden) conectar.t = setTimeout(conectar, Math.min(60e3, 1000 * 2 ** tentativas++) * (.7 + Math.random() * .6));
  estado();
}
// Trocar de Wi-Fi para 4G ou o notebook dormir mata a conexão sem avisar ninguém. No silêncio, a página pergunta "oi"; sem resposta, abre outra.
function vigiar() {
  if (!ws) return;
  const agora = performance.now();
  if (ws.readyState === 0 ? agora - ouvi > 2 * RESPOSTA : perguntei && agora - perguntei > RESPOSTA) caiu();
  else if (ws.readyState === 1 && !perguntei && agora - ouvi > (noar ? RESPOSTA : 60e3)) { perguntei = agora; ws.send("oi"); }
}
function recado(r) {
  if ("noar" in r) noar = r.noar;
  if ("gente" in r) $("gente").textContent = r.gente > 1 ? r.gente + " assistindo" : "";
  if (noar) ultima = Math.max(ultima, performance.now());
  estado();
}
// Aba escondida: depois de meio minuto larga a conexão, para não gastar a internet de quem saiu.
document.addEventListener("visibilitychange", () => {
  clearTimeout(escondida);
  if (document.hidden) escondida = setTimeout(() => { const w = ws; ws = null; w?.close(); }, 30e3);
  else if (!ws && !ANTIGO) { tentativas = 0; conectar(); }
});

/* ---------- tocar os quadros ---------- */
function receber({ chave, painel: p, quadros }) {
  const agora = performance.now(), ini = linha;
  if (Object.keys(p).length) fila.push({ t: linha + (quadros[0]?.ms ?? 0), painel: p });
  for (const q of quadros) { linha += q.ms; fila.push({ t: linha, q }); }
  if (fila.length > 900) fila.splice(0, fila.length - 900);                                          // um minuto; só enche assim com a aba escondida
  if (!quadros.length) return;
  const primeiro = ini + quadros[0].ms;
  if (desloc === null || primeiro + desloc < agora) desloc = agora + FOLGA - primeiro;               // começo, ou a rede engasgou: recomeça com folga
  else if (linha + desloc > agora + ATRASO_MAX) desloc = agora + FOLGA - primeiro;                    // cheguei no meio: pula o que já passou
}
function tocar() {
  requestAnimationFrame(tocar);
  if (desloc === null) { while (fila.length) { const f = fila.shift(); if (f.painel) mostrar(f.painel); } return; }
  const t = performance.now() - desloc; let q = null, bot = 0;
  while (fila.length && fila[0].t <= t) { const f = fila.shift(); if (f.painel) mostrar(f.painel); else { q = f.q; bot = f.q.botoes; } }
  if (!q) return;
  for (let i = 0; i < N; i++) pixels[i] = RGBA[q.cores[i]];
  ctx.putImageData(imagem, 0, 0);
  const noAr = ["vivo", "ensaio"].includes(document.body.dataset.estado);
  BOTOES.forEach((b, k) => botoes[b]?.classList.toggle("aceso", noAr && !!(bot >> k & 1)));
}

/* ---------- painel ---------- */
const hms = (s) => `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(Math.floor(s) % 60).padStart(2, "0")}`;
const poe = (id, t) => { const e = $(id); if (e.textContent !== t) e.textContent = t || "\u00a0"; };
const novo = (tag, texto, classe) => { const e = document.createElement(tag); if (texto != null) e.textContent = texto; if (classe) e.className = classe; return e; };
function barra(u, f) { f = Math.max(0, Math.min(1, f || 0)); u.style.width = f * 100 + "%"; u.className = f > .5 ? "" : f > .2 ? "meia" : "pouca"; u.setAttribute("role", "img"); u.setAttribute("aria-label", `vida: ${Math.round(f * 100)}%`); return u; }
function relogio() {
  const corre = painel?.sit === "jogando" && noar && performance.now() - ultima < SEM_SINAL && painel.zerou == null;
  const t = hms(painel?.zerou ?? segBase + (corre ? (performance.now() - segQuando) / 1000 : 0));
  if (relogio.t === t) return; relogio.t = t;
  $("relogio").setAttribute("aria-label", t); $("relogio").replaceChildren(...[...t].map((c) => novo("span", c, c === ":" ? "p" : "")));
}
function mostrar(p) {
  painel = p; segBase = p.seg || 0; segQuando = performance.now(); relogio();
  poe("partida", p.partida ? `Partida ${p.partida}` + (p.vel === "acelerada" ? ", acelerada" : "") : "Partida");
  $("trilho").style.width = p.passo[1] ? 100 * p.passo[0] / p.passo[1] + "%" : 0;
  poe("progresso", p.passo[0] ? `Passo ${p.passo[0]} de ${p.passo[1]} da rota` : "");
  if (p.passo[1]) poe("n-passos", String(p.passo[1]));
  poe("agora", p.agora); poe("porque", p.porque); poe("lugar", p.lugar);

  const l = p.luta; $("luta").hidden = !l; $("leu").hidden = !!l; poe("pensa-titulo", l ? `Lutando contra ${l.contra}` : "Leu na tela");
  if (l) {
    poe("jogada", l.jogada); poe("motivo", l.motivo);
    poe("ele-nome", l.ele.n); poe("ele-nivel", l.ele.nv ? "Nv " + l.ele.nv : ""); barra($("ele-hp"), l.ele.hp);
    poe("eu-nome", l.eu.n); poe("eu-nivel", l.eu.nv ? "Nv " + l.eu.nv : ""); barra($("eu-hp"), l.eu.hp / l.eu.max);
  } else poe("leu", p.leu || "Nada escrito agora.");

  poe("n-insignias", `${p.ins.length} de 8`);
  [...$("insignias").children].forEach((li, k) => { const tem = p.ins.includes(k + 1); li.className = tem ? "" : "falta"; li.title = li.ariaLabel = NOMES[k] + (tem ? "" : " (falta)"); });
  $("time").replaceChildren(...(p.time.length ? p.time.map((m) => {
    const li = novo("li", null, m.hp === 0 ? "caido" : ""), b = novo("i", null, "barra"); b.append(barra(novo("u"), m.hp / m.max));
    li.append(novo("span", m.n), novo("b", m.nv ? `Nv ${m.nv}` : ""), b); return li;
  }) : [novo("li", "Ainda sem Pokémon", "vazio")]));

  estado();
}

/* ---------- no ar ou não ---------- */
function estado() {
  const sit = painel?.sit, some = performance.now() - ultima > SEM_SINAL; let e, rotulo, titulo, texto;
  if (ANTIGO) [e, rotulo, titulo, texto] = ["fora", "Navegador antigo", "Navegador antigo demais", "Atualize o navegador ou abra em outro aparelho para assistir."];
  else if (noar === null) [e, rotulo, titulo, texto] = tentativas ? ["fora", "Sem conexão", "Sem conexão", "Não consegui conectar. Estou tentando de novo."] : ["conectando", painel ? "Reconectando" : "Conectando", painel ? "Reconectando" : "Conectando", "A imagem já aparece."];
  else if (!noar) [e, rotulo, titulo, texto] = ["fora", "Fora do ar", "Fora do ar", painel ? "Esta foi a última imagem que chegou. A transmissão volta sozinha, pode deixar a página aberta." : "O robô não está transmitindo agora. Pode deixar a página aberta: ela volta sozinha."];
  else if (some) [e, rotulo, titulo, texto] = ["fora", "Sem sinal", "Sem sinal", "A imagem parou de chegar. Estou vendo se a conexão caiu."];
  else if (sit === "manutencao") [e, rotulo, titulo, texto] = ["manutencao", "Em manutenção", "Em manutenção", painel.aviso === "desligado para manutenção" ? "O robô foi desligado por enquanto." : "O robô falhou várias vezes seguidas e parou de insistir. Ele tenta de novo mais tarde."];
  else if (sit === "intervalo") [e, rotulo, titulo, texto] = ["intervalo", "Intervalo", "A próxima partida já começa", painel.aviso ? `A última parou: ${painel.aviso}.` : ""];
  else if (sit === "parado") [e, rotulo, titulo, texto] = ["parado", "Robô parado", "O robô parou de jogar", "Se ele não voltar sozinho, a partida recomeça em alguns minutos."];
  else if (!painel) [e, rotulo, titulo, texto] = ["conectando", "Conectando", "Conectando", "A imagem já aparece."];
  else [e, rotulo] = painel.ensaio ? ["ensaio", "Ensaio com partida gravada"] : ["vivo", "Ao vivo"];
  if (document.body.dataset.estado !== e) { document.body.dataset.estado = e; if (e !== "vivo" && e !== "ensaio") Object.values(botoes).forEach((b) => b.classList.remove("aceso")); }
  poe("sinal", rotulo); if (titulo) { poe("aviso-titulo", titulo); poe("aviso-texto", texto); }
}

$("insignias").append(...DESENHOS.map((d) => { const li = novo("li", null, "falta"); li.innerHTML = d; return li; }));
if (CODIGO) { const a = $("codigo"); a.href = CODIGO; delete a.dataset.falta; $("codigo-nota").textContent = "Python, com um guia para rodar em casa."; }
setInterval(() => { vigiar(); relogio(); estado(); }, 250);
relogio(); estado(); tocar(); if (!document.hidden && !ANTIGO) conectar();                                 // aba aberta em segundo plano só conecta quando alguém olhar
