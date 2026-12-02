-- Angel Baby: sentarse a recuperar HP o MP (02/12/2026, "dar la opcion de configurar recuperar hp o mp cuando este en
-- cierto %: que se siente hasta llenar al 100"). El robot del cliente ya lo sabe hacer (991/992 "Below %HP/%MP
-- auto-rest" con sus campos 988/989 en wnd01, variables AF_BOL_ISRESTINLOWHP/MP y AF_INT_LOWHP/MP), pero el
-- autofight.lua de la version USA lo apaga y lo esconde en LoadAutoFightSetting. Se envuelve esa funcion: se guarda
-- lo que tenia el jugador, se deja correr la original y se vuelve a poner y a mostrar. El servidor regenera sentado.
if not AOF_DESCANSO and LoadAutoFightSetting then
  AOF_DESCANSO = true
  local original = LoadAutoFightSetting

  local function mostrar()
    if not WND_AUTOFIGHT or not window.isexist(WND_AUTOFIGHT) then
      return
    end
    for _, id in ipairs({988, 989, 991, 992}) do
      local w = window.find(WND_AUTOFIGHT, id)
      if w then
        window.show(w, true)
      end
    end
    LoadCheckButton(991, AF_BOL_ISRESTINLOWHP)
    LoadCheckButton(992, AF_BOL_ISRESTINLOWMP)
    LoadEditField(988, AF_INT_LOWHP)
    LoadEditField(989, AF_INT_LOWMP)
  end

  LoadAutoFightSetting = function()
    local hp = game.getrobotvar_bool(AF_BOL_ISRESTINLOWHP)
    local mp = game.getrobotvar_bool(AF_BOL_ISRESTINLOWMP)
    local ok, r = pcall(original)
    game.setrobotvar_bool(AF_BOL_ISRESTINLOWHP, hp == true)
    game.setrobotvar_bool(AF_BOL_ISRESTINLOWMP, mp == true)
    pcall(mostrar)
    if ok then
      return r
    end
    return 1
  end

  -- por si la ventana ya estaba creada cuando llega esto
  pcall(mostrar)
end
