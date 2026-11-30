-- Mas resoluciones en System > Display > Rslt. (server/resoluciones.py, 30/11/2026: "que implica agregar mas
-- resoluciones" -> "hazlo", paso 1). El sys.lua del cliente solo ofrece 1280 X 768 y 1280 X 800 si el ejecutable
-- define __WIDE_SCREEN, y este no lo define; el cliente ya trae su diseno y su pantalla de carga de 1280. Aqui se
-- reemplazan la lista (PopListDown) y la eleccion (ChangeWndSize) con las cuatro, cada ancha solo si la tarjeta la
-- admite (system.issupportvideomode). OnSysChangeOK sigue guardando y cambiando la resolucion como siempre.
-- "anade las demas resoluciones" (30/11/2026): las anchas de hoy. El motor es de 2007: si alguna se ve mal o lo cierra,
-- se quita de aqui.
-- "se crashea al seleccionarlas" (30/11/2026): el motor tiene buferes fijos de como mucho 1280 x 800. Mas grande se
-- cierra al cambiarla (angel.dat 0x004B1190, fila -33) y arrancando en 1920 x 1080 se cuelga dibujando basura. Se
-- quedan las cuatro que trae el cliente (las dos de 1280 las escondia sin __WIDE_SCREEN).
AOF_RESOLUCIONES = {{800, 600}, {1024, 768}, {1280, 768}, {1280, 800}}

function PopListDown(dwID, dwCmdID, dwParam, pParam)
  local Wnd = window.parent(dwID)
  local Wnd_hd = window.create(12035, Wnd, 0, 0)
  if Wnd_hd ~= nil then
    -- En ventana (GameWndFullScreenTemp falso) vale cualquier tamano que quepa en el escritorio; issupportvideomode
    -- mira los modos de pantalla completa y escondia las de 1280 ("no salen", 30/11/2026).
    local ventana = not GameWndFullScreenTemp
    for i, r in ipairs(AOF_RESOLUCIONES) do
      if i <= 2 or ventana or system.issupportvideomode(r[1], r[2]) then
        window.insertitemstrappnum(Wnd_hd, " " .. r[1] .. " X " .. r[2], 0, i - 1)
      end
    end
  end
  return 1
end

function ChangeWndSize(dwID, dwCmdID, dwParam, pParam)
  local Wnd_hd = window.parent(dwID)
  local dwSelect = window.getitemappdata(dwID, dwParam)
  local r = AOF_RESOLUCIONES[(dwSelect or 0) + 1]
  if r then
    GameWndSizeWidthTemp = r[1]
    GameWndSizeHeightTemp = r[2]
  end
  local Sta = window.find(Wnd_hd, 12034)
  if Sta ~= 0 then
    window.settitle(Sta, GameWndSizeWidthTemp .. " X " .. GameWndSizeHeightTemp)
  end
  window.destroy(dwID)
  IsSysChange = true
  return 1
end
