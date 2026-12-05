"""05/12/2026: "los de sword, axe spear y bow quiten mp calculalo en base a lvl del poder comienza en 190 pm pero sube el
coldown a 2s de ellos". Sword Trap, Shaking Beat, Dancing Stab y Bomb Snipe gastan mana (190 a nivel 32 ... 380 a nivel
64), nada de SP, y tienen 2 s de enfriamiento como minimo (combate.ajustes_de_fila)."""
import pathlib
import struct
import sys
from types import SimpleNamespace as NS

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'server'))
import app
import cliente_local
import combate as cb
import login

SWORD_TRAP = 607


def test_costes_por_nivel():
    for ids in ((607, 616, 627, 638, 649), (707, 716, 727, 738, 749), (807, 816, 827, 838, 849),
                (908, 920, 934, 948, 962)):
        datos = [cb.datos_magia(i) for i in ids]
        assert [d['mp'] for d in datos] == [190, 238, 285, 333, 380]
        assert [d['cost_sp'] for d in datos] == [0] * 5
        assert all(d['cd_ms'] >= 2000 for d in datos)
    assert cb.datos_magia(607)['cd_ms'] == 2000 and cb.datos_magia(908)['cd_ms'] == 2000


def _lanzar(sp, mp):
    p = login.Personaje(hp=20000, hp_max=100000, mp=mp, mp_max=150000)
    p.tile_x, p.tile_y = 100, 100
    p.habilidades = [(9, 50, 0)]   # Sword
    m = cb.Monstruo(9999, 999999, 'Dummy', (100, 100))
    m.hp = m.hp_max = 10 ** 9
    packets = []
    s = NS(personaje=p, rol='mundo', entity_id=p.entity_id, inventario={3: 10}, sp=sp,
           monstruos={9999: m}, usuario=None, muerto=False, objetivo_actual=None,
           enviar=lambda *pk: packets.extend(pk), enviar_inmediato=lambda *pk: packets.extend(pk))
    app.Servidor.__new__(app.Servidor).manejar(s, 0x0006, None, None, 'test',
                                                struct.pack('<HI', SWORD_TRAP, p.entity_id))
    return s, packets


def test_sin_sp_sale_y_cobra_el_mana():
    s, _ = _lanzar(sp=0, mp=1000)
    assert s.personaje.mp == 1000 - 190
    assert s.sp == 0


def test_sin_mana_no_sale():
    s, packets = _lanzar(sp=5000, mp=100)
    assert s.personaje.mp == 100 and s.sp == 5000
    assert any(b'Not enough Mana' in pk for pk in packets if isinstance(pk, (bytes, bytearray)))


def test_el_xml_del_cliente():
    fila = ('<法術 編號="607" 名稱="Sword Trap I" 技能限制1="劍術技能" 技能等限="32" 消耗SP燈="1000" HP="190" '
            '前置時間="300" 後置時間="1900" />')
    xml = ('<root>\n' + fila + '\n<法術 編號="605" 名稱="Cross Chop I" 技能等限="40" 消耗SP燈="1000" '
           '後置時間="1000" />\n</root>').encode('utf-8')
    out = cliente_local._parchear_aoe_arma_xml_bytes(xml).decode('utf-8')
    trap = out.splitlines()[1]
    # en el cliente 1 s (bloquea a los demas poderes de mana ese tiempo); los 2 s los pone el servidor
    assert '消耗MP="190"' in trap and '消耗SP燈' not in trap and '後置時間="1000"' in trap
    assert out.splitlines()[2] == xml.decode('utf-8').splitlines()[2]            # los demas, intactos
    assert cliente_local._parchear_aoe_arma_xml_bytes(out.encode('utf-8')).decode('utf-8') == out   # y no cambia otra vez


def _enfriamientos(packets):
    return [struct.unpack_from('<HIBBII', pk, 0)[4:] for pk in packets
            if isinstance(pk, (bytes, bytearray)) and pk[:2] == b'\x1d\x00' and pk[7] == 3]


def test_al_cliente_1_s_y_el_servidor_cuenta_2():
    """El cliente para toda la barra el tiempo del 0x001D: se le manda 1 s; los 2 s del poder los cuenta el servidor."""
    import time
    s, packets = _lanzar(sp=0, mp=5000)
    assert {ms for _, ms in _enfriamientos(packets)} == {1000}
    srv = app.Servidor.__new__(app.Servidor)
    cuerpo = struct.pack('<HI', SWORD_TRAP, s.personaje.entity_id)
    # a los 1,5 s el cliente lo da por listo: ni sale ni se le manda otro enfriamiento (pararia la barra otra vez)
    s.ultimo_uso[SWORD_TRAP] = time.time() - 1.5
    s._lanzando_hasta = {}
    del packets[:]
    srv.manejar(s, 0x0006, None, None, 'test', cuerpo)
    assert s.personaje.mp == 5000 - 190 and not _enfriamientos(packets)
    # pasados los 2 s, sale
    s.ultimo_uso[SWORD_TRAP] = time.time() - 2.05
    srv.manejar(s, 0x0006, None, None, 'test', cuerpo)
    assert s.personaje.mp == 5000 - 380
