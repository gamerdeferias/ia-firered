// Quantas pessoas diferentes abriram a página em cada dia, sem cookie e sem guardar quem são.
// Cada visita vira um código embaralhado com um "sal" sorteado para aquele dia. Na primeira visita do dia seguinte o sal e os códigos
// são apagados: sobra só o total, e ninguém consegue ligar a visita de um dia à de outro.
const MAIOR_DIA = 20000;                                      // dali em diante para de anotar gente nova: alguém está abusando
const ROBO = /bot|crawl|spider|preview|headless|python|curl|wget|facebookexternalhit|whatsapp/i;

export const ehRobo = (navegador) => !navegador || ROBO.test(navegador);
export const diaDe = (quando = new Date()) => new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Sao_Paulo" }).format(quando);   // 2026-12-30

export class Contagem {
  constructor(sql) {
    this.sql = sql;
    sql.exec("CREATE TABLE IF NOT EXISTS visitas (dia TEXT PRIMARY KEY, pessoas INTEGER NOT NULL, aberturas INTEGER NOT NULL)");
    sql.exec("CREATE TABLE IF NOT EXISTS sal (dia TEXT PRIMARY KEY, sal TEXT NOT NULL)");
    sql.exec("CREATE TABLE IF NOT EXISTS hoje (quem TEXT PRIMARY KEY)");
  }
  sal(dia) {
    const [s] = this.sql.exec("SELECT sal FROM sal WHERE dia = ?", dia).toArray();
    if (s) return s.sal;
    const novo = crypto.randomUUID();
    this.sql.exec("DELETE FROM sal"); this.sql.exec("DELETE FROM hoje"); this.sql.exec("INSERT INTO sal VALUES (?, ?)", dia, novo);
    return novo;
  }
  // abriu = false quando é a mesma página se reconectando: a pessoa conta (se for nova no dia), a abertura não.
  soma(dia, quem, abriu) {
    const [v] = this.sql.exec("SELECT pessoas FROM visitas WHERE dia = ?", dia).toArray();
    let nova = 0;
    if ((v?.pessoas ?? 0) < MAIOR_DIA && !this.sql.exec("SELECT 1 FROM hoje WHERE quem = ?", quem).toArray().length) { this.sql.exec("INSERT INTO hoje VALUES (?)", quem); nova = 1; }
    if (nova || abriu) this.sql.exec("INSERT INTO visitas VALUES (?1, ?2, ?3) ON CONFLICT (dia) DO UPDATE SET pessoas = pessoas + ?2, aberturas = aberturas + ?3", dia, nova, abriu ? 1 : 0);
  }
  lista(dias = 60) { return this.sql.exec("SELECT dia, pessoas, aberturas FROM visitas ORDER BY dia DESC LIMIT ?", dias).toArray(); }
}
