"""Las esquinas de color de la ventana Gear (30/11/2026): "aplicar esos corners de colores en base al color del nombre del
item, azul items azules, dorado items dorados". El color es el 顏色 de item.xml (黃 dorado = 1, 藍 azul = 2; blanco
o sin color, nada). La ranura N del equipo es la casilla 3900 + N de la ventana (1 cabeza ... 10 montura, 11 / 12 el
segundo juego de armas) y la insignia (175) la 3913. Las ventanas e imagenes: tools/ventana_marcos_equipo.py; el Lua:
lua/marcos_equipo.lua. Se manda al conectar y en cada cambio de equipo (presencia.notificar_equipo), solo si cambia.
"""
import logging
import pathlib
import sqlite3

log = logging.getLogger('marcos_equipo')

COLORES = {'黃': 1, '藍': 2}
RANURAS = {r: 3900 + r for r in range(1, 13)}
RANURAS[175] = 3913
_LUA = None
_COLOR = None


def _cargar():
    global _COLOR
    _COLOR = {}
    db = pathlib.Path(__file__).parent.parent / 'corpus' / 'content.db'
    try:
        con = sqlite3.connect(str(db))
        con.text_factory = str
        for t in ('item', 'item2', 'item3', 'item4', 'item5', 'item6', 'item7', 'item8', 'item9'):
            try:
                for iid, c in con.execute('select id, "顏色" from %s where "顏色" is not null' % t):
                    if str(iid).isdigit() and c in COLORES:
                        _COLOR[int(iid)] = COLORES[c]
            except sqlite3.Error:
                continue
        con.close()
    except Exception:
        log.exception('marcos de equipo: colores de item.xml')


def color_de(item_id) -> int:
    if _COLOR is None:
        _cargar()
    try:
        return _COLOR.get(int(item_id or 0), 0)
    except (TypeError, ValueError):
        return 0


def colores(ses) -> dict:
    """{casilla: color} de lo que lleva puesto."""
    bolsa = getattr(ses, 'inventario', None) or {}
    out = {}
    for r, cas in RANURAS.items():
        c = color_de(bolsa.get(r))
        if c:
            out[cas] = c
    return out


def enviar(ses, forzar=False):
    global _LUA
    if getattr(ses, 'personaje', None) is None:
        return
    try:
        import canal_lua
        t = colores(ses)
        if not forzar and getattr(ses, '_marcos_equipo', None) == t:
            return
        pk = []
        if not getattr(ses, '_marcos_lua', False):
            if _LUA is None:
                _LUA = (canal_lua.CARPETA / 'marcos_equipo.lua').read_text(encoding='utf-8')
            pk.append(canal_lua.paquete(_LUA))
            ses._marcos_lua = True
        pk.append(canal_lua.llamar('AofMarcosEquipo', t))
        ses._marcos_equipo = t
        ses.enviar(*pk)
    except Exception:
        log.debug('marcos de equipo', exc_info=True)
