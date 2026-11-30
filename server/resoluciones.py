"""Mas resoluciones en System > Display (30/11/2026): 1280 X 768 y 1280 X 800, que el cliente trae pero esconde sin
__WIDE_SCREEN. El Lua (lua/resoluciones.lua) se manda una vez al conectar."""
import logging

log = logging.getLogger('resoluciones')
_LUA = None


def enviar(ses):
    global _LUA
    try:
        import canal_lua
        if _LUA is None:
            _LUA = (canal_lua.CARPETA / 'resoluciones.lua').read_text(encoding='utf-8')
        ses.enviar(canal_lua.paquete(_LUA))
        log.info('resoluciones: lua mandado a %s', getattr(getattr(ses, 'personaje', None), 'nombre', '?'))
    except Exception:
        log.debug('resoluciones', exc_info=True)
