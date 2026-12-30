// Mostra o contador. A chave vem depois do # do endereço, que o navegador não manda para o servidor nem para outros sites.
const aviso = document.getElementById("aviso"), tabela = document.querySelector("table"), n = (x) => x.toLocaleString("pt-BR");
async function mostra() {
  const chave = location.hash.slice(1);
  if (!chave) { aviso.textContent = "Falta a chave no fim do endereço."; return; }
  const r = await fetch("/contagem", { headers: { authorization: "Bearer " + chave } }).catch(() => null);
  if (!r?.ok) { aviso.textContent = r?.status === 401 ? "Chave recusada." : "Não consegui carregar. Tente de novo daqui a pouco."; return; }
  const { agora, dias } = await r.json();
  aviso.textContent = `${agora === 1 ? "1 pessoa assistindo" : n(agora) + " pessoas assistindo"} agora.` + (dias.length ? "" : " Ninguém entrou ainda desde que o contador foi ligado.");
  tabela.hidden = !dias.length;
  tabela.tBodies[0].replaceChildren(...dias.map((d) => {
    const tr = document.createElement("tr"), dia = document.createElement("th"); dia.scope = "row"; dia.textContent = d.dia.split("-").reverse().join("/"); tr.append(dia);
    for (const v of [d.pessoas, d.aberturas]) { const td = document.createElement("td"); td.textContent = n(v); tr.append(td); }
    return tr;
  }));
}
addEventListener("hashchange", mostra); mostra(); setInterval(() => { if (!document.hidden) mostra(); }, 60e3);
