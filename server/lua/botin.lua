-- La lista de botin del monstruo (server/botin_ventana.py, 01/12/2026): la bolsa junto a la vida del monstruo
-- seleccionado (boton 58080 de wnd01.xml, tools/ventana_botin.py) pide la lista; el servidor contesta con BotinAbrir.
-- Cada fila lleva la foto del objeto (window.seticon con game.getitemicon, como el Item Mall nuevo) y la lista entera
-- llega de una vez: las flechas pasan de pagina aqui, sin preguntar al servidor.
local CMD_BOTIN = 182
local FILAS = 8
local L_TITULO, L_SUB, L_PIE, L_PAGINA = 58001, 58002, 58003, 58005
local B_ANTERIOR, B_SIGUIENTE = 58006, 58007
local L_FOTO, L_TEXTO, L_PCT, L_BARRA = 58010, 58020, 58030, 58050
local L_MARCO = 58040
local MARCO = {3950, 3951}        -- los recuadros de la ventana Gear: 1 dorado, 2 azul (color del nombre)
WND_BOTIN = WND_BOTIN or 0
-- "se puede cachear cada loot por mob en el cliente, asi no viaja al vps cada vez" (01/12/2026): lo que ya se vio se
-- guarda aqui por el nombre del monstruo (solo si el servidor dice que ese nombre es unico) y la bolsa lo abre sin
-- preguntar. Se vacia al entrar (este archivo se manda de nuevo) y cuando cambia tu tasa de drop (el servidor manda
-- BOTIN_CACHE = {}).
BOTIN_CACHE = {}
BOTIN_ACTUAL = nil       -- {titulo, sub, pie, filas}
BOTIN_PAGINA = 1

local function en(id)
  return window.find(WND_BOTIN, id)
end

local function corto(texto, n)
  texto = tostring(texto or "")
  if string.len(texto) > n then
    return string.sub(texto, 1, n - 2) .. ".."
  end
  return texto
end

local function paginas()
  local n = BOTIN_ACTUAL and table.getn(BOTIN_ACTUAL[4]) or 0
  return math.max(1, math.ceil(n / FILAS))
end

-- El boton de la bolsa: la lista del monstruo que tienes seleccionado (de la cache si ya se vio).
function OnCommandBotin(dwID, dwCmdID, dwParam, pParam)
  -- El nombre del monstruo, de la propia ventanita (el 510 es su nombre).
  local nombre = ""
  local h = window.find(window.parent(dwID), 510)
  if h and h ~= 0 then
    nombre = window.gettitle(h) or ""
  end
  local c = BOTIN_CACHE[nombre]
  if nombre ~= "" and c then
    BotinAbrir(c[1], c[2], c[3], c[4])
    return 1
  end
  game.netcommand2(CMD_BOTIN, 1, 0)
  return 1
end

-- Pinta la pagina BOTIN_PAGINA. filas: {{item, nombre, "12.50%", barra 0..100, color 0/1/2}, ...}
function BotinPintar()
  if not window.isexist(WND_BOTIN) or not BOTIN_ACTUAL then
    return
  end
  local filas = BOTIN_ACTUAL[4]
  local total = paginas()
  BOTIN_PAGINA = math.max(1, math.min(BOTIN_PAGINA, total))
  window.settitle(en(L_TITULO), corto(BOTIN_ACTUAL[1], 46))
  window.settitle(en(L_SUB), corto(BOTIN_ACTUAL[2], 52))
  window.settitle(en(L_PIE), corto(BOTIN_ACTUAL[3], 32))
  window.settitle(en(L_PAGINA), BOTIN_PAGINA .. "/" .. total)
  window.show(en(B_ANTERIOR), total > 1)
  window.show(en(B_SIGUIENTE), total > 1)
  window.show(en(L_PAGINA), total > 1)
  for i = 0, FILAS - 1 do
    local f = filas[(BOTIN_PAGINA - 1) * FILAS + i + 1]
    window.show(en(L_FOTO + i), f ~= nil)
    window.show(en(L_MARCO + i), f ~= nil and MARCO[f[5] or 0] ~= nil)
    window.show(en(L_TEXTO + i), f ~= nil)
    window.show(en(L_PCT + i), f ~= nil)
    window.show(en(L_BARRA + i), f ~= nil)
    if f then
      window.seticon(en(L_FOTO + i), game.getitemicon(f[1]))
      if MARCO[f[5] or 0] then
        window.seticon(en(L_MARCO + i), MARCO[f[5]])
      end
      window.settitle(en(L_TEXTO + i), corto(f[2], 30))
      window.settitle(en(L_PCT + i), f[3])
      window.setrange(en(L_BARRA + i), 0, 100)
      window.setpos(en(L_BARRA + i), f[4])
    end
  end
end

function OnBotinAnterior(dwID, dwCmdID, dwParam, pParam)
  BOTIN_PAGINA = BOTIN_PAGINA - 1
  if BOTIN_PAGINA < 1 then
    BOTIN_PAGINA = paginas()
  end
  BotinPintar()
  return 1
end

function OnBotinSiguiente(dwID, dwCmdID, dwParam, pParam)
  BOTIN_PAGINA = BOTIN_PAGINA + 1
  if BOTIN_PAGINA > paginas() then
    BOTIN_PAGINA = 1
  end
  BotinPintar()
  return 1
end

-- clave: el nombre del monstruo si se puede guardar en la cache ("" si hay otro monstruo con el mismo nombre).
function BotinAbrir(titulo, sub, pie, filas, clave)
  if clave and clave ~= "" then
    BOTIN_CACHE[clave] = {titulo, sub, pie, filas}
  end
  BOTIN_ACTUAL = {titulo, sub, pie, filas}
  BOTIN_PAGINA = 1
  if window.isexist(WND_BOTIN) then
    window.setforeground(WND_BOTIN)
  else
    WND_BOTIN = window.create(58000, 0, 0, SYSTEM_HANDLER)
    if not window.isexist(WND_BOTIN) then
      -- Al servidor, para su log: 9 = no se pudo (cliente sin el parche de la ventana 58000).
      game.netcommand2(CMD_BOTIN, 9, 0)
      return
    end
    window.move(WND_BOTIN, SYSTEM_SCREEN_WIDTH / 2 - 165, 100)
    window.regsetting(WND_BOTIN, "WND_BOTIN")      -- recuerda donde la deja el jugador
  end
  window.settitle(WND_BOTIN, "Loot")
  BotinPintar()
end
