-- PONTE entre o robô (Python) e o emulador (BizHawk). Regra: só VER A TELA e APERTAR BOTÃO.
-- De propósito NÃO existe aqui: ler ou escrever memória, savestate, trapaça. O Python só tem estes comandos:
--   HOLD teclas n [solta]  segura as teclas por n quadros e solta por [solta] quadros
--   RUN n                  deixa o jogo andar n quadros
--   TELA                   manda a imagem que está na tela (PNG 240x160)
--   FIM                    larga o controle (o jogo continua aberto)
-- VEL (variável de ambiente) = % da velocidade: 100 = normal, 6400 = sem limite.
comm.socketServerSetTimeout(60000)
local vel = tonumber(os.getenv("VEL") or "100")
client.speedmode(vel); if vel >= 6400 then emu.limitframerate(false) end; pcall(function() client.SetSoundOn(false) end)
local OK = {A=1, B=1, Up=1, Down=1, Left=1, Right=1, Start=1, Select=1, L=1, R=1}
local last = "HELLO"
while true do
  if last then comm.socketServerSend(last) end
  local cmd, rest = tostring(comm.socketServerResponse()):match("^(%S+)%s*(.*)$")
  local a, b, c = (rest or ""):match("^(%S*)%s*(%S*)%s*(%S*)")
  last = "ok"
  if cmd == "HOLD" then
    local k = {}
    for t in a:gmatch("[^,]+") do if OK[t] then k[t] = true end end
    for i = 1, tonumber(b) do joypad.set(k); emu.frameadvance() end
    for i = 1, tonumber(c ~= "" and c or "0") do emu.frameadvance() end
  elseif cmd == "RUN" then
    for i = 1, tonumber(a) do emu.frameadvance() end
  elseif cmd == "TELA" then
    comm.socketServerScreenShot(); last = nil
  elseif cmd == "FIM" then
    break
  else                       -- 60 s sem comando: não mandar resposta que ninguém pediu (desalinhava todas as seguintes)
    emu.frameadvance(); last = nil
  end
end
