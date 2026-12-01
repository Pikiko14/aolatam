"""La lista de botin del monstruo (01/12/2026): "al lado de la hp del mob que salga un icono de bolsita que al hacer click
me diga el loot list con sus % que tiene el mob".

  * El boton: una bolsa del propio juego (el icono del objeto "A Bag of Pearl", shape/item/i0532) a la derecha de la
    ventanita del monstruo seleccionado: la 509 de wnd01.xml (la 520 es la de los NPC). Llama a
    OnCommandBotin (server/lua/botin.lua), que pide la lista al servidor (game.netcommand2(182, 1, 0)).
  * La ventana 58000 de wnd03.xml: el monstruo y su nivel, tu tasa de drop, FILAS filas (objeto, % y una barra) y un
    pie con el oro. La llena BotinDatos (server/lua/botin.lua) con lo que calcula server/botin_ventana.py.

Ids: 58000..58099 (libres en wnd01..wnd05): ventana y textos 58000..58007 (pagina y flechas), filas 58010+i (foto),
58020+i (nombre), 58030+i (%), 58050+i (barra), iconos 58070..58071, el boton 58080.

    python tools/ventana_botin.py [--vista CARPETA]
"""
import pathlib
import re
import sys

from PIL import Image, ImageDraw

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'tools'))
import ventana_pet_defense as vp  # noqa: E402
from icono_subasta import SALIDA, a_shp  # noqa: E402

MARCA = 'aolat lista de botin'
V_BOTIN, L_TITULO, L_SUB, L_PIE, L_FONDO = 58000, 58001, 58002, 58003, 58004
L_PAGINA, B_ANTERIOR, B_SIGUIENTE = 58005, 58006, 58007
L_FOTO, L_TEXTO, L_PCT, L_BARRA = 58010, 58020, 58030, 58050   # + 0..FILAS-1
L_MARCO = 58040                                          # + 0..FILAS-1: el recuadro dorado o azul de la foto
I_FLECHA_IZQ, I_FLECHA_DER = 2569, 2571                  # las flechas de pagina del propio juego (bolsas de wnd02)
I_FONDO, I_BARRA = 58070, 58071
BOTON = 58080
# Solo la del monstruo con barra de vida: la 520 ("sin barra") es la que usan los NPC ("no debe salir en los npc").
VENTANAS_MONSTRUO = (509,)
ICONO_BOLSA = 'i0532'                                   # "A Bag of Pearl": un saco marron
BOTON_XY_WH = (119, -6, 30, 34)                          # a la derecha de la ventanita (117 de ancho)
# "deben salir las fotos de los items, y tambien todos los items": cada fila lleva la foto (boton de 36 con
# window.seticon(game.getitemicon(item)), como el Item Mall nuevo) y la lista va por paginas de FILAS.
FILAS = 8
W = 320
CABEZA = 50                                             # titulo y tasa
FILA_Y0, PASO = 54, 42
FOTO = 36
H = FILA_Y0 + FILAS * PASO + 30
PCT_W = 70
TEXTO_X = 12 + FOTO + 8
BARRA_X, BARRA_W, BARRA_H = TEXTO_X, W - TEXTO_X - 12, 4


def fila_y(i):
    return FILA_Y0 + PASO * i


def fondo():
    im = vp._degradado(W, H, vp.FONDO_ARRIBA, vp.FONDO_ABAJO)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W - 1, H - 1), outline=vp._rgba(vp.LINEA))
    d.rounded_rectangle((6, 4, W - 7, CABEZA - 4), radius=6, fill=vp._rgba(vp.SUPERFICIE), outline=vp._rgba(vp.LINEA))
    for i in range(FILAS):
        y = fila_y(i)
        d.rounded_rectangle((6, y - 2, W - 7, y + PASO - 4), radius=5, fill=vp._rgba(vp.SUPERFICIE_2))
        d.rounded_rectangle((11, y, 12 + FOTO, y + FOTO + 1), radius=4, fill=(6, 9, 16, 255),
                            outline=vp._rgba(vp.LINEA))
        d.rounded_rectangle((BARRA_X - 1, y + 24, BARRA_X + BARRA_W, y + 25 + BARRA_H), radius=2,
                            fill=(6, 9, 16, 255), outline=vp._rgba(vp.LINEA))
    return im


def barra():
    """El relleno de la barra: oro del juego, mas claro arriba."""
    im = Image.new('RGBA', (BARRA_W, BARRA_H), (0, 0, 0, 255))
    d = ImageDraw.Draw(im)
    arriba, abajo = (255, 228, 150), (196, 138, 44)
    for y in range(BARRA_H):
        v = y / max(1, BARRA_H - 1)
        d.line((0, y, BARRA_W, y), fill=tuple(int(arriba[k] + (abajo[k] - arriba[k]) * v) for k in range(3)) + (255,))
    return im


def piezas() -> dict:
    return {'aolat_botin_fondo': fondo(), 'aolat_botin_barra': barra()}


def bloque() -> str:
    hijos = [(L_TITULO, vp._texto(L_TITULO, 14, 8, W - 28, vp.C_ORO)),
             (L_SUB, vp._texto(L_SUB, 14, 26, W - 28, vp.C_TENUE))]
    for i in range(FILAS):
        y = fila_y(i)
        hijos += [(L_FOTO + i, vp._w('WND_CLASS_BUTTON', L_FOTO + i, 12, y + 1, FOTO, FOTO, ' icon="0"',
                                     'bsHCenter="" bsVCenter=""')),
                  # "el recuadro dorado o azul en base al nombre" (01/12/2026): los marcos de la ventana Gear (3950 oro,
                  # 3951 azul, tools/ventana_marcos_equipo.py), 2 px por fuera de la foto. Detras de ella y oculto.
                  (L_MARCO + i, vp._w('WND_CLASS_BASE', L_MARCO + i, 10, y - 1, FOTO + 4, FOTO + 4, ' icon="0"',
                                      'wsTransparent=""')),
                  (L_TEXTO + i, vp._texto(L_TEXTO + i, TEXTO_X, y + 5, W - TEXTO_X - 16 - PCT_W, vp.C_BLANCO)),
                  (L_PCT + i, vp._texto(L_PCT + i, W - 12 - PCT_W, y + 5, PCT_W, vp.C_ACENTO, '', ' ssRight=""')),
                  (L_BARRA + i, vp._w('WND_CLASS_PROGRESS', L_BARRA + i, BARRA_X, y + 25, BARRA_W, BARRA_H,
                                      ' picon="%d"' % I_BARRA, 'wsVisible="" psHorizontal=""'))]
    pie_y = H - 22
    hijos += [(L_PIE, vp._texto(L_PIE, 12, pie_y, W - 120, vp.C_TENUE)),
              (B_ANTERIOR, vp._boton(B_ANTERIOR, W - 92, pie_y, 14, 14, I_FLECHA_IZQ, 'OnBotinAnterior', 'Previous')),
              (L_PAGINA, vp._texto(L_PAGINA, W - 74, pie_y, 44, vp.C_BLANCO, '', ' ssHCenter=""')),
              (B_SIGUIENTE, vp._boton(B_SIGUIENTE, W - 26, pie_y, 14, 14, I_FLECHA_DER, 'OnBotinSiguiente', 'Next')),
              (L_FONDO, vp._w('WND_CLASS_BASE', L_FONDO, 0, 0, W, H, ' icon="%d"' % I_FONDO))]
    xml = [vp._dlg(V_BOTIN, 'Loot', W, H, [c for c, _ in hijos])] + [x for _, x in hijos]
    iconos = [vp._icono(I_FONDO, 'aolat_botin_fondo'), vp._icono(I_BARRA, 'aolat_botin_barra')]
    return '    <!-- %s -->\n%s%s    <!-- /%s -->\n' % (MARCA, ''.join(xml), ''.join(iconos), MARCA)


def _quitar_marca(texto):
    return re.sub(r'[ \t]*<!-- %s -->.*?<!-- /%s -->\n' % (MARCA, MARCA), '', texto, flags=re.S)


def wnd03(texto: str) -> str:
    nl = '\r\n' if '\r\n' in texto else '\n'
    texto = _quitar_marca(texto.replace('\r\n', '\n'))
    fin = texto.rindex('</root>')
    return (texto[:fin] + bloque() + texto[fin:]).replace('\n', nl)


def wnd01(texto: str) -> str:
    """El boton de la bolsa como hijo de las dos ventanitas del monstruo. Idempotente."""
    nl = '\r\n' if '\r\n' in texto else '\n'
    texto = _quitar_marca(texto.replace('\r\n', '\n'))
    texto = re.sub(r'\n[ \t]*<child>%d</child>' % BOTON, '', texto)
    for wid in VENTANAS_MONSTRUO:
        m = re.search(r'<window class="WND_CLASS_BASE" id="%d"[^>]*>.*?(\n([ \t]*)<child>\d+</child>)\n[ \t]*</window>'
                      % wid, texto, flags=re.S)
        if not m:
            raise SystemExit('no esta la ventana del monstruo %d en wnd01.xml' % wid)
        texto = texto[:m.end(1)] + '\n' + m.group(2) + '<child>%d</child>' % BOTON + texto[m.end(1):]
    x, y, w, h = BOTON_XY_WH
    boton_xml = ('    <!-- %s -->\n' % MARCA
                 + '    <window class="WND_CLASS_BUTTON" range="%d,%d,%d,%d" id="%d" icon="%d" tooltip="10043" '
                   'tooltext="Loot list">\n        <style wsVisible="" />\n'
                   '        <OnCommand>OnCommandBotin</OnCommand>\n    </window>\n' % (x, y, w, h, BOTON, BOTON)
                 + '    <icon id="%d" dir="\\item\\" normal="%s" focus="normal" down="normal" disable="normal" />\n'
                   % (BOTON, ICONO_BOLSA)
                 + '    <!-- /%s -->\n' % MARCA)
    fin = texto.rindex('</root>')
    return (texto[:fin] + boton_xml + texto[fin:]).replace('\n', nl)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--vista', help='carpeta donde dejar las piezas en .png para mirarlas')
    a = ap.parse_args()
    SALIDA.mkdir(parents=True, exist_ok=True)
    p = piezas()
    for nombre, im in p.items():
        (SALIDA / (nombre + '.shp')).write_bytes(a_shp(im))
        if a.vista:
            pathlib.Path(a.vista).mkdir(parents=True, exist_ok=True)
            im.save(pathlib.Path(a.vista) / (nombre + '.png'))
    vp._reescribir(vp.ENG / 'wnd03.xml', wnd03)
    vp._reescribir(vp.ENG / 'wnd01.xml', wnd01)
    print('Lista de botin: %d piezas, boton en las ventanas %s' % (len(p), VENTANAS_MONSTRUO))


if __name__ == '__main__':
    main()
