"""El fondo de la pantalla de login (03/11/2026): la imagen del usuario en vez de la ciudad del cielo del cliente.

El fondo es shape/log/w038_01.shp: 1573x768, 16 bits (RGB565), opaco, una tirada entera por fila y anclado en
x 1573. Se deja el archivo del cliente tal cual (cabecera, filas, anclaje) y solo se cambian sus pixeles por los de
tools/originales/fondo_login.png, escalada para cubrir 1573x768 y recortada por arriba y por abajo (se quita mas de
abajo, que en la imagen es suelo liso, para no cortar el logo de arriba).

    python tools/fondo_login.py
    python tools/generar_parche.py
"""
import pathlib
import struct
import sys

from PIL import Image

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'tools' / 'editor_mapas'))

# 12/11/2026, "aca igual cambia el logo y la imagen de fondo": la misma imagen que el launcher (launcher/arte).
ORIGEN = RAIZ / 'launcher' / 'arte' / 'cielo.webp'
SALIDA = RAIZ / 'parches' / 'extras' / 'shape' / 'log' / 'w038_01.shp'
# 01/12/2026, "aca tambien se ve eso negro": 1920 x 1080. El juego la centra en horizontal y la pega arriba, asi que en
# 1920 x 1080 cubre toda la pantalla y en las chicas se ve su centro (sin el borde de abajo).
ANCHO, ALTO = 1920, 1080
ARRIBA = 0.25           # de lo que sobra en alto, esta parte se quita de arriba y el resto de abajo


def _a565(r, g, b):
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def _a_la_derecha(im: Image.Image) -> Image.Image:
    """12/11/2026: la imagen del cielo es menos ancha que el fondo (1573) y el juego en 1024 solo ensena el centro
    (x 274..1298): escalada para cubrir, las chicas de la izquierda quedaban fuera. Va a toda la altura, pegada a la
    derecha, y el hueco de la izquierda se rellena con su borde en espejo y difuminado."""
    from PIL import ImageFilter
    im = im.resize((round(im.width * ALTO / im.height), ALTO), Image.LANCZOS)
    x = ANCHO - im.width
    lienzo = Image.new('RGB', (ANCHO, ALTO))
    # 12/11/2026: la seleccion de personaje ensena el fondo corrido (x 1077..1573 y luego 0..528): el hueco queda en
    # medio de la pantalla, entre el borde derecho de la imagen (por la vuelta) y el izquierdo. Era el borde izquierdo
    # en espejo y muy borroso; ahora son los dos bordes en espejo, cada uno pegado a su lado, fundidos poco a poco.
    izq = im.crop((0, 0, x, ALTO)).transpose(Image.FLIP_LEFT_RIGHT)                   # sigue al borde izquierdo
    der = im.crop((im.width - x, 0, im.width, ALTO)).transpose(Image.FLIP_LEFT_RIGHT)  # sigue al derecho, por la vuelta
    mezcla = Image.linear_gradient('L').rotate(-90, expand=True).resize((x, ALTO))      # 255 a la izquierda, 0 a la derecha
    hueco = Image.composite(der, izq, mezcla).filter(ImageFilter.GaussianBlur(2))
    lienzo.paste(hueco, (0, 0))
    lienzo.paste(im, (x, 0))
    return lienzo


def cubrir(im: Image.Image) -> Image.Image:
    im = im.convert('RGB')
    if im.width * ALTO / im.height < ANCHO:
        return _a_la_derecha(im)
    k = max(ANCHO / im.width, ALTO / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x = (im.width - ANCHO) // 2
    y = int((im.height - ALTO) * ARRIBA)
    return im.crop((x, y, x + ANCHO, y + ALTO))


def escribir(im: Image.Image) -> bytes:
    """El SHP de 16 bits del fondo, entero: cabecera de 80 bytes como la del cliente, una tirada por fila (+ su fin) y los
    pixeles fila a fila. Medido en el w038_01 original (1573 x 768): [TLHS, 1, 2, 512, 0, ancho, alto, ancla x = ancho,
    0, 2 * alto, ancho * alto, inicio de pixeles x2]; filas de 16 bytes (cnt, x0, off; 0, 0xFFFF, 0)."""
    px = im.load()
    tabla = 80
    filas = tabla + 4 * ALTO
    pix = filas + 16 * ALTO
    cab = struct.pack('<20I', 0x53484C54, 1, 2, 512, 0, ANCHO, ALTO, ANCHO, 0, 2 * ALTO, ANCHO * ALTO, pix, pix,
                      0, 0, 0, 0, 0, 0, 0)
    b = bytearray(cab)
    b += b''.join(struct.pack('<I', filas + 16 * y) for y in range(ALTO))
    b += b''.join(struct.pack('<HHIHHI', ANCHO, 0, pix + 2 * ANCHO * y, 0, 0xFFFF, 0) for y in range(ALTO))
    for y in range(ALTO):
        b += b''.join(struct.pack('<H', _a565(*px[x, y])) for x in range(ANCHO))
    return bytes(b)


def main():
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_bytes(escribir(cubrir(Image.open(ORIGEN))))
    print('escrito', SALIDA.relative_to(RAIZ), ANCHO, ALTO)


if __name__ == '__main__':
    main()
