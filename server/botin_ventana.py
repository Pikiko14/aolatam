"""La lista de botin del monstruo (01/12/2026): "al lado de la hp del mob que salga un icono de bolsita que al hacer
click me diga el loot list con sus % que tiene el mob".

La bolsa (boton 58080 junto a la ventanita del monstruo, tools/ventana_botin.py) llama a OnCommandBotin
(lua/botin.lua), que manda c2s 0x002F [u8 182][u32 1][u32 0]. Se contesta con BotinAbrir(titulo, sub, pie, filas) para
el ULTIMO monstruo que el jugador selecciono (app: 0x0016 accion 0x0c, que guarda ses.botin_objetivo).

Las probabilidades salen de combate.tabla_botin: las mismas reglas que el drop de verdad, con la tasa del jugador
(servidor, fin de semana y sus buffs de drop). a = 8/9: el cliente dice si pudo crear la ventana 58000 (para el log).
"""
import logging
import struct
import weakref

import canal_lua

log = logging.getLogger('botin_ventana')

CMD_BOTIN = 182
MAX_FILAS = 80                 # el 0x01A0 tiene un tope de tamano; ninguna tabla oficial pasa de 40
_LUA = None


def enviar_lua(ses):
    """El Lua de la ventana (la funcion del boton), una vez al entrar."""
    global _LUA
    try:
        if _LUA is None:
            _LUA = (canal_lua.CARPETA / 'botin.lua').read_text(encoding='utf-8')
        ses.enviar(canal_lua.paquete(_LUA))
    except Exception:
        log.debug('botin.lua', exc_info=True)


def seleccionar(ses, m):
    """El jugador hizo clic en el monstruo `m` (lo llama app con el 0x0016 accion 0x0c)."""
    vigilar_tasa(ses)
    try:
        ses.botin_objetivo = weakref.ref(m)
    except TypeError:
        ses.botin_objetivo = lambda: m


def _pct(p: float) -> str:
    v = p * 100
    if v >= 99.995:
        return '100%'
    if v >= 10:
        return '%.1f%%' % v
    if v >= 0.01:
        return '%.2f%%' % v
    return '<0.01%'


def _rango_oro(m):
    """(minimo, maximo) de oro como combate.botin, sin tirar."""
    import combate
    import configuracion
    t = combate._tabla_oro()
    fila = t.get('por_monstruo', {}).get(str(int(getattr(m, 'npc_type', 0) or 0)))
    if fila:
        medio, var = int(fila[0]), int(fila[1] if len(fila) > 1 else 0)
    else:
        nv = max(0, min(combate.NIVEL_MAXIMO, int(getattr(m, 'nivel', 1) or 1)))
        tramos = t.get('por_tramo') or {}
        medio = var = 0
        if tramos:
            clave = str((nv // 10) * 10)
            if clave not in tramos:
                claves = sorted(int(k) for k in tramos)
                clave = str(claves[-1] if nv > claves[-1] else claves[0])
            medio = int(tramos[clave])
            var = medio // 4
    if medio <= 0:
        medio, var = 5, 2
    tasa = configuracion.TASA_ORO_BASE
    return max(1, int(round(max(1, medio - var) * tasa))), max(1, int(round((medio + var) * tasa)))


_NOMBRES = None


def nombre_unico(nombre: str) -> bool:
    """Si ningun otro monstruo del juego se llama igual: solo entonces el cliente lo guarda en su cache por el nombre
    (hay homonimos de cien niveles de diferencia, con otro botin)."""
    global _NOMBRES
    if _NOMBRES is None:
        import collections
        import pathlib
        import sqlite3
        _NOMBRES = collections.Counter()
        try:
            con = sqlite3.connect(pathlib.Path(__file__).parent.parent / 'corpus' / 'content.db')
            for (n,) in con.execute('select name from monster'):
                _NOMBRES[str(n or '').strip().lower()] += 1
            con.close()
        except Exception:
            log.debug('nombres de monstruos', exc_info=True)
    return _NOMBRES.get((nombre or '').strip().lower(), 0) == 1


def vigilar_tasa(ses):
    """Si la tasa de drop del jugador cambio (buff, fin de semana) desde la ultima lista, vacia la cache del cliente.
    Lo llama app al seleccionar un monstruo: solo viaja algo cuando cambia."""
    import configuracion
    try:
        tasa = round(configuracion.multiplicador_drop(getattr(getattr(ses, 'personaje', None), 'buffs', None)), 4)
    except Exception:
        return
    antes = getattr(ses, 'botin_tasa', None)
    ses.botin_tasa = tasa
    if antes is not None and antes != tasa:
        ses.enviar(canal_lua.paquete('BOTIN_CACHE = {}'))


def datos(ses, m):
    """(titulo, sub, pie, filas) para BotinAbrir."""
    import combate
    import configuracion
    import marcos_equipo
    import misiones
    buffs = getattr(getattr(ses, 'personaje', None), 'buffs', None)
    nombre = str(getattr(m, 'nombre', '') or 'Monster')
    nivel = int(getattr(m, 'nivel', 0) or 0)
    titulo = '%s  Lv. %d' % (nombre, nivel) if nivel else nombre
    if getattr(m, 'propio', None):
        # Monstruo propio (Dark Cavern): su caja y sus piedras de Holy, con las probabilidades del json (como botin_propio).
        b = combate.monstruos_propios().get('botin', {})
        tabla = [(int(b['caja']), 1, float(b.get('prob_caja', 0)))] if b.get('caja') else []
        tabla += [(int(iid), 1, float(prob)) for iid, prob in b.get('piedras_holy', [])]
        tabla.sort(key=lambda f: -f[2])
    else:
        tabla = combate.tabla_botin(m.npc_type, nombre=nombre, nivel=nivel, buffs=buffs)
    tasa = configuracion.multiplicador_drop(buffs)
    sub = 'Your drop rate: x%s' % ('%.2f' % tasa).rstrip('0').rstrip('.')
    if not tabla:
        sub = 'This monster drops no items.'
    mayor = max([p for _i, _c, p in tabla if p] or [1.0])
    filas = []
    # TODAS ("tambien todos los items"): el cliente las pasa por paginas de 8. Cada fila: {item, nombre, %, barra, color}.
    for it, ct, p in tabla[:MAX_FILAS]:
        texto = misiones.nombre_item(int(it)) or ('Item %d' % it)
        if ct > 1:
            texto += ' x%d' % ct
        # El color del nombre (1 dorado, 2 azul) para el recuadro de la foto, como en la ventana Gear.
        filas.append([int(it), texto, _pct(p), max(2, int(round(100 * p / mayor))), marcos_equipo.color_de(it)])
    lo, hi = _rango_oro(m)
    pie = 'Gold: %s - %s' % ('{:,}'.format(lo), '{:,}'.format(hi))
    return titulo, sub, pie, filas


def abrir(ses):
    import clases
    ref = getattr(ses, 'botin_objetivo', None)
    m = ref() if ref else None
    if m is None:
        ses.enviar(clases.aviso('Click a monster first, then press the bag.', tipo=7))
        return
    try:
        nombre = str(getattr(m, 'nombre', '') or '')
        clave = nombre if nombre and not getattr(m, 'propio', None) and nombre_unico(nombre) else ''
        ses.enviar(canal_lua.llamar('BotinAbrir', *datos(ses, m), clave))
    except Exception:
        log.exception('lista de botin de %s', getattr(m, 'nombre', '?'))


def procesar(ses, cuerpo) -> bool:
    """El 0x002F de la lista de botin. True si era suyo."""
    if len(cuerpo) < 9 or cuerpo[0] != CMD_BOTIN:
        return False
    a, b = struct.unpack_from('<II', cuerpo, 1)
    nombre = getattr(getattr(ses, 'personaje', None), 'nombre', '?')
    if a in (8, 9):
        log.info('%s: ventana de botin %s (%d)', nombre, 'creada' if a == 8 else 'NO se pudo crear', b)
        return True
    if a == 1:
        abrir(ses)
    return True
