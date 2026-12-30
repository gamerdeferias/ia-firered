// O servidor da página: um Durable Object ("Sala") recebe a transmissão e repassa a quem está assistindo.
//
//   /transmitir   só o transmissor, com o token (WebSocket)
//   /assistir     qualquer visitante, só para receber (WebSocket)
//   /contagem     quantas pessoas por dia; só com a chave das visitas
//   o resto       arquivos da pasta public
//
// No próprio PC este arquivo faz tudo (wrangler.jsonc). Publicado, a página e a porta ficam no Cloudflare Pages (pasta pages)
// e daqui só a Sala é usada (pasta sala), porque o Pages não pode ter Durable Object próprio.
//
// Feito para caber no plano grátis: mensagem que sai não é cobrada, a que entra conta 1/20 de requisição, e o objeto usa a API de hibernação,
// então só paga duração enquanto o código está rodando (alguns milissegundos por segundo).
import { DurableObject } from "cloudflare:workers";
import { Contagem, diaDe, ehRobo } from "./contagem.js";
import { contagem, entra, nao } from "./porta.js";

const MAIOR = 256 * 1024;        // bytes por mensagem do transmissor
const VISITANTES = 800;          // conexões ao mesmo tempo
const POR_ENDERECO = 50;         // conexões do mesmo endereço (família, escola, operadora de celular)
const GUARDA_A_CADA = 5 * 60e3;  // grava a última imagem no disco no máximo a cada 5 min
const CHAVE = 2, CONTINUA = 1;

export default {
  fetch(pedido, env) {
    const { pathname } = new URL(pedido.url);
    if (pathname === "/transmitir" || pathname === "/assistir") return entra(pedido, env);
    if (pathname === "/contagem") return contagem(pedido, env);
    return env.ASSETS ? env.ASSETS.fetch(pedido) : nao(404, "Nada aqui.");
  },
};

export class Sala extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.trecho = [];                                         // mensagens desde a última chave: quem chega recebe todas e já entra no meio
    this.guardado = 0; this.contou = 0; this.avisei = -1;
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("oi", "oi"));
  }

  get transmissor() { return this.ctx.getWebSockets("transmissor").find((w) => w.readyState === WebSocket.OPEN); }
  get plateia() { return this.ctx.getWebSockets("visitante").filter((w) => w.readyState === WebSocket.OPEN); }

  get contagem() { return this.contador ??= new Contagem(this.ctx.storage.sql); }

  async fetch(pedido) {
    const { pathname, searchParams } = new URL(pedido.url);
    if (pathname === "/contagem") return Response.json({ agora: this.plateia.length, dias: this.contagem.lista() }, { headers: { "cache-control": "no-store" } });
    const [fora, dentro] = Object.values(new WebSocketPair());
    if (pathname === "/transmitir") {
      for (const w of this.ctx.getWebSockets("transmissor")) fecha(w, 4000, "outro transmissor entrou");
      this.ctx.acceptWebSocket(dentro, ["transmissor"]); this.trecho = [];
      manda(dentro, JSON.stringify({ plateia: this.plateia.length, chave: true }));
      this.avisa(true);
      return new Response(null, { status: 101, webSocket: fora });
    }
    const casa = rede(pedido.headers.get("cf-connecting-ip") || "local"), de = "de:" + (await resumo("sala " + casa));
    if (this.ctx.getWebSockets("visitante").length >= VISITANTES) return nao(503, "Casa cheia. Tente daqui a pouco.");
    if (this.ctx.getWebSockets(de).length >= POR_ENDERECO) return nao(429, "Muitas janelas abertas neste endereço.");
    this.ctx.acceptWebSocket(dentro, ["visitante", de]);
    const t = this.transmissor, n = this.plateia.length;
    manda(dentro, JSON.stringify({ noar: !!t, gente: n }));
    if (this.trecho.length) for (const m of this.trecho) manda(dentro, m);
    else { const u = await this.ctx.storage.get("ultima"); if (u) manda(dentro, u); }
    if (t) manda(t, JSON.stringify({ plateia: n, chave: !this.trecho.length }));
    try { await this.conta(casa, pedido.headers.get("user-agent"), !searchParams.has("volta")); } catch (x) { console.error("contagem:", x); }     // o contador nunca derruba a transmissão
    return new Response(null, { status: 101, webSocket: fora });
  }

  async conta(casa, navegador, abriu) {
    if (ehRobo(navegador)) return;
    const dia = diaDe(); this.contagem.soma(dia, await resumo(`${this.contagem.sal(dia)} ${casa} ${navegador}`), abriu);
  }

  async webSocketMessage(ws, m) {
    if (!this.ctx.getTags(ws).includes("transmissor")) return fecha(ws, 1008, "visitante só assiste");
    if (typeof m === "string") return;
    const tipo = m.byteLength ? new Uint8Array(m, 0, 1)[0] : 0;
    if (m.byteLength > MAIOR || (tipo !== CHAVE && tipo !== CONTINUA)) return fecha(ws, 1009, "mensagem recusada");
    if (tipo === CHAVE) this.trecho = [m];
    else if (this.trecho.length && this.trecho.length < 60) this.trecho.push(m);
    else { this.trecho = []; manda(ws, JSON.stringify({ chave: true })); }      // acordei sem a imagem inteira: peço uma
    const gente = this.plateia, agora = Date.now();
    for (const w of gente) manda(w, m);
    if (agora - this.contou > 5000 && gente.length !== this.avisei) this.avisa(true);
    if (tipo === CHAVE && agora - this.guardado > GUARDA_A_CADA) { this.guardado = agora; await this.ctx.storage.put("ultima", m); }
  }

  async webSocketClose(ws) { await this.saiu(ws); }
  async webSocketError(ws) { await this.saiu(ws); }
  async saiu(ws) {
    fecha(ws, 1000, "");
    if (!this.ctx.getTags(ws).includes("transmissor")) { const t = this.transmissor; if (t) manda(t, JSON.stringify({ plateia: this.plateia.filter((w) => w !== ws).length })); return; }
    if (this.transmissor) return;                             // já entrou outro no lugar
    const ultima = this.trecho.find((m) => new Uint8Array(m, 0, 1)[0] === CHAVE);
    if (ultima) await this.ctx.storage.put("ultima", ultima);
    this.trecho = []; this.avisa(false);
  }

  avisa(noar) {
    const gente = this.plateia, t = JSON.stringify({ noar, gente: gente.length });
    this.contou = Date.now(); this.avisei = gente.length;
    for (const w of gente) manda(w, t);
  }
}

function manda(ws, m) { try { ws.send(m); } catch { /* foi embora */ } }
function fecha(ws, codigo, motivo) { try { ws.close(codigo, motivo); } catch { /* já estava fechado */ } }
// IPv6: cada casa tem uma quantidade enorme de endereços, que só têm em comum o começo (a rede). É ele que conta.
function rede(ip) {
  if (!ip.includes(":")) return ip;
  const [a, b = ""] = ip.split("::"), ini = a ? a.split(":") : [], fim = b ? b.split(":") : [];
  return [...ini, ...Array(Math.max(0, 8 - ini.length - fim.length)).fill("0"), ...fim].slice(0, 4).join(":");
}
// O endereço do visitante nunca é guardado nem mostrado: só um resumo curto, enquanto a conexão dura (limite de abuso) ou até o dia virar (contagem.js).
async function resumo(s) {
  const h = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  return Array.from(h.slice(0, 8), (b) => b.toString(16).padStart(2, "0")).join("");
}
