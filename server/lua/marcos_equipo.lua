-- Las esquinas de color de la ventana Gear (server/marcos_equipo.py, tools/ventana_marcos_equipo.py, 30/11/2026): bajo cada
-- casilla (3901..3913) hay una ventana 3930+ con cuatro esquinas; aqui se enciende con el color del nombre del objeto
-- (1 dorado, 2 azul) o se apaga. El servidor manda AofMarcosEquipo({[casilla] = color, ...}) al entrar y al cambiar
-- el equipo. Las armas del segundo juego (3911 / 3912) estan en el mismo sitio que las del primero (3903 / 3904).
AOF_MARCOS = AOF_MARCOS or {}
local ICONO = {3950, 3951}
local CASILLAS = {3901, 3902, 3903, 3904, 3905, 3906, 3907, 3908, 3909, 3910, 3913}

local function aplicar_marcos()
  if not WND_EQUIP or not window.isexist(WND_EQUIP) then
    return
  end
  local pagina = window.find(WND_EQUIP, 2002)
  if not pagina or pagina == 0 then
    return
  end
  for _, cas in ipairs(CASILLAS) do
    local w = window.find(pagina, 3930 + cas - 3901)
    if w and w ~= 0 then
      local color = AOF_MARCOS[cas] or 0
      if EQUIP_WEAPON_SET == 1 and (cas == 3903 or cas == 3904) then
        color = AOF_MARCOS[cas + 8] or 0
      end
      if color > 0 and ICONO[color] then
        window.seticon(w, ICONO[color])
        window.show(w, true)
      else
        window.show(w, false)
      end
    end
  end
end

function AofMarcosEquipo(t)
  AOF_MARCOS = t or {}
  aplicar_marcos()
end

if not AOF_MARCOS_HOOK then
  AOF_MARCOS_HOOK = true
  for _, nombre in ipairs({"CreateEquipWnd", "UpdateWeaponSet", "OnEquipChangePage"}) do
    local f = _G[nombre]
    if f then
      _G[nombre] = function(a, b, c, d)
        local r = f(a, b, c, d)
        aplicar_marcos()
        return r
      end
    end
  end
end
