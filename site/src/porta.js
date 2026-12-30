// A porta de entrada: confere o token de quem transmite, a chave de quem vê as visitas e a origem de quem assiste, e só então chama a Sala.
export const nao = (codigo, texto) => new Response(texto, { status: codigo, headers: { "content-type": "text/plain; charset=utf-8" } });

async function confere(pedido, certo) {
  const dado = (pedido.headers.get("authorization") || "").replace(/^Bearer /, "");
  if (!certo || certo.length < 24 || !dado) return false;
  const h = (s) => crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  const [a, b] = await Promise.all([h(dado), h(certo)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

export async function contagem(pedido, env) {
  if (!(await confere(pedido, env.CHAVE_VISITAS))) return nao(401, "Chave recusada.");
  return env.SALA.get(env.SALA.idFromName("sala")).fetch(pedido);
}

export async function entra(pedido, env) {
  const url = new URL(pedido.url), transmite = url.pathname === "/transmitir";
  if (pedido.headers.get("upgrade")?.toLowerCase() !== "websocket") return nao(426, "Aqui só entra WebSocket.");
  if (transmite) {
    if (!(await confere(pedido, env.TOKEN_TRANSMISSOR))) return nao(401, "Token recusado.");
  } else {
    const origem = pedido.headers.get("origin");             // outra página não pode gastar a cota desta
    if (origem && (!URL.canParse(origem) || new URL(origem).host !== url.host)) return nao(403, "Origem recusada.");
  }
  return env.SALA.get(env.SALA.idFromName("sala")).fetch(pedido);
}
