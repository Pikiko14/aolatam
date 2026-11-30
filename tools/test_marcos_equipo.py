"""Esquinas de color en la ventana Gear segun el color del nombre del objeto (30/11/2026)."""
import pathlib
import sys
from types import SimpleNamespace as NS

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'server'))
import marcos_equipo as me  # noqa: E402


def test_colores_por_casilla_y_solo_si_cambia():
    me._cargar()
    oro = next(i for i, c in me._COLOR.items() if c == 1)
    azul = next(i for i, c in me._COLOR.items() if c == 2)
    enviados = []
    ses = NS(personaje=NS(), inventario={1: oro, 3: azul, 175: oro, 120: oro},
             enviar=lambda *pk: enviados.extend(pk))
    assert me.colores(ses) == {3901: 1, 3903: 2, 3913: 1}           # la mochila (120) no cuenta
    me.enviar(ses)
    assert len(enviados) == 2 and b'AofMarcosEquipo' in enviados[1]  # el Lua la primera vez y la llamada
    me.enviar(ses)
    assert len(enviados) == 2                                         # igual: nada
    ses.inventario[1] = 0
    me.enviar(ses)
    assert len(enviados) == 3 and b'[3901]' not in enviados[2]


def test_el_xml_pone_los_marcos_detras_de_las_casillas():
    t = (RAIZ / 'parches' / 'extras' / 'setting' / 'eng' / 'wnd03.xml').read_text(encoding='utf-8')
    i = t.index('id="2002"')
    pagina = t[i:t.index('</window>', i)]
    assert pagina.index('<child>3913</child>') < pagina.index('<child>3930</child>')
    assert pagina.count('<!-- marco -->') == 11
