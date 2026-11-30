"""Las esquinas de color de la ventana Gear (30/11/2026): "podemos aplicar esos corners de colores en base al color del
nombre del item, azul items azules, dorado items dorados??".

Las esquinas naranjas que ya salen las pinta el propio cliente (WND_CLASS_ITEMBUTTON, sin imagen en ningun XML) y no
se pueden recolorear. Debajo de cada casilla de la pagina de equipo (2002) va una ventana nuestra del mismo tamano con
un recuadro del color del nombre (item.xml 顏色: 黃 dorado, 藍 azul). Va DETRAS de la casilla (el cliente pinta
la primera hija encima, asi que se anaden al final): el icono del objeto (32x32) deja libre el borde de 2 px donde
se ven las esquinas, y la casilla sigue recibiendo clics, arrastres y tooltip. server/lua/marcos_equipo.lua las
enciende con el color que manda server/marcos_equipo.py.

Ids: ventanas 3930..3942 (una por casilla 3901..3913), iconos 3950 (dorado) y 3951 (azul).

    python tools/ventana_marcos_equipo.py [--vista CARPETA]
"""
import pathlib
import re
import sys

from PIL import Image, ImageDraw

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'tools'))
from icono_subasta import SALIDA, a_shp  # noqa: E402

WND03 = RAIZ / 'parches' / 'extras' / 'setting' / 'eng' / 'wnd03.xml'
MARCA = 'aolat marcos de equipo'
PAGINA = 2002
CASILLAS = {3901: (59, 10), 3902: (10, 23), 3903: (10, 62), 3904: (108, 62), 3905: (10, 123), 3906: (108, 123),
            3907: (108, 23), 3908: (10, 162), 3909: (108, 162), 3910: (59, 177), 3913: (59, 93)}
LADO = 36
# El recuadro va POR FUERA de la casilla (40x40 desde x-2, y-2): dentro lo tapaban los iconos que llenan los 36 px
# ("no sale bien aca", la Body de arriba a la izquierda, 30/11/2026).
FUERA = 2
MARCO = LADO + 2 * FUERA
MARCO0 = 3930                     # + (casilla - 3901)
ICONOS = {3950: ('aolat_marco_oro', (251, 204, 72)), 3951: ('aolat_marco_azul', (80, 160, 255))}
GRUESO = 2


def marco(color):
    """40x40 transparente con un recuadro seguido de GRUESO px del color que rodea la casilla ("puede ser un recuadro
    seguido??", 30/11/2026; antes eran cuatro esquinas en L)."""
    im = Image.new('RGBA', (MARCO, MARCO), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    n = MARCO - 1
    for g in range(GRUESO):
        d.rectangle((g, g, n - g, n - g), outline=tuple(color) + (255,))
    return im


def bloque():
    xml = ['    <!-- %s (tools/ventana_marcos_equipo.py) -->\n' % MARCA]
    for cas, (x, y) in CASILLAS.items():
        xml.append('    <window class="WND_CLASS_STATIC" id="%d" range="%d,%d,%d,%d" icon="3950">\n'
                   '        <style />\n    </window>\n' % (MARCO0 + cas - 3901, x - FUERA, y - FUERA, MARCO, MARCO))
    for iid, (nombre, _c) in ICONOS.items():
        xml.append('    <icon id="%d" dir="\\wnd01\\" normal="%s" focus="normal" down="normal" disable="normal" />\n'
                   % (iid, nombre))
    xml.append('    <!-- /%s -->\n' % MARCA)
    return ''.join(xml)


def wnd03(texto):
    nl = '\r\n' if '\r\n' in texto else '\n'
    texto = texto.replace('\r\n', '\n')
    texto = re.sub(r'[ \t]*<!-- %s .*?<!-- /%s -->\n' % (MARCA, MARCA), '', texto, flags=re.S)
    texto = re.sub(r'\n[ \t]*<child>39[34]\d</child><!-- marco -->', '', texto)
    m = re.search(r'(<window class="WND_CLASS_BASE" id="%d"[^>]*>.*?)(\n[ \t]*</window>)' % PAGINA, texto, re.S)
    if not m or '<child>3913</child>' not in m.group(1):
        raise SystemExit('no encuentro la pagina de equipo (%d) en wnd03.xml' % PAGINA)
    hijos = ''.join('\n        <child>%d</child><!-- marco -->' % (MARCO0 + c - 3901) for c in CASILLAS)
    texto = texto[:m.end(1)] + hijos + texto[m.end(1):]
    fin = texto.rindex('</root>')
    return (texto[:fin] + bloque() + texto[fin:]).replace('\n', nl)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--vista')
    a = ap.parse_args()
    SALIDA.mkdir(parents=True, exist_ok=True)
    for _iid, (nombre, color) in ICONOS.items():
        im = marco(color)
        (SALIDA / (nombre + '.shp')).write_bytes(a_shp(im))
        if a.vista:
            pathlib.Path(a.vista).mkdir(parents=True, exist_ok=True)
            im.resize((LADO * 4, LADO * 4), Image.NEAREST).save(pathlib.Path(a.vista) / (nombre + '.png'))
    crudo = WND03.read_bytes()
    bom = crudo.startswith(b'\xef\xbb\xbf')
    texto = (crudo[3:] if bom else crudo).decode('utf-8')
    WND03.write_bytes((b'\xef\xbb\xbf' if bom else b'') + wnd03(texto).encode('utf-8'))
    print('marcos de equipo: wnd03.xml y', len(ICONOS), 'iconos')


if __name__ == '__main__':
    main()
