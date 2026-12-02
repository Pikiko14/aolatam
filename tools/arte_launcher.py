"""Las imagenes del launcher (02/12/2026, "ajusta nuestro cliente agregando el link de la web, discord y rehaz las imagenes").

Todo sale del arte propio de la web (tools/web_sitio/assets) y va dentro del exe (tools/compilar_launcher.py mete todos los
launcher/*.jpg como recursos; launcher/Ventana.cs los pinta). Al doble del tamano en pantalla, el exe los escala:

    cabecera.jpg        la franja de arriba (980x220): ilustracion con el emblema (el del icono) y el nombre a la izquierda
    banner0..2.jpg      el carrusel grande de la izquierda (560x260), con su texto pintado abajo

    python tools/arte_launcher.py
    python tools/compilar_launcher.py --ip <IP-del-VPS> --probar
"""
import pathlib

from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ARTE = RAIZ / 'tools' / 'web_sitio' / 'assets'
DST = RAIZ / 'launcher'
S = 2
FUENTE = r'C:\Windows\Fonts\seguibl.ttf'


def ilus(n):
    return Image.open(ARTE / ('angels-online-%02d.jpg' % n)).convert('RGBA')


def recorte(im, w, h, cx=.5, cy=.5, zoom=1.0):
    """Recorta im a la proporcion w:h centrado en (cx, cy) (fracciones) y lo escala a w x h."""
    r = w / h
    cw = min(im.width, im.height * r) / zoom
    ch = cw / r
    x = min(max(0, im.width * cx - cw / 2), im.width - cw)
    y = min(max(0, im.height * cy - ch / 2), im.height - ch)
    return im.crop((round(x), round(y), round(x + cw), round(y + ch))).resize((w, h), Image.LANCZOS)


def degradado(w, h, arriba, abajo):
    g = Image.new('RGBA', (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        g.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(arriba, abajo)))
    return g.resize((w, h))


def texto_con_borde(d, xy, s, tam, relleno, borde=(14, 22, 70, 255), ancho=None, anchor='la'):
    f = ImageFont.truetype(FUENTE, tam)
    d.text(xy, s, font=f, fill=relleno, stroke_width=ancho or max(2, tam // 9), stroke_fill=borde, anchor=anchor)


ALTO_CABECERA = 220


def cabecera():
    W, H = 980 * S, ALTO_CABECERA * S
    im = recorte(ilus(2), W, H, cx=.5, cy=.38)
    # el logo va a la izquierda: un velo azul por ese lado y oscuro abajo, donde empieza el cuerpo
    velo = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(velo).ellipse((-W * .12, -H * .4, W * .46, H * 1.3), fill=(8, 16, 60, 165))
    im.alpha_composite(velo.filter(ImageFilter.GaussianBlur(70)))
    im.alpha_composite(degradado(W, H // 3, (8, 14, 40, 0), (8, 14, 40, 220)), (0, H - H // 3))
    # 02/12/2026, "este deberia ser el logo del launcher": el emblema redondo (el mismo del icono del exe) y el nombre al lado
    emblema = Image.open(DST / 'emblema.png').convert('RGBA')
    emblema = emblema.crop(emblema.getbbox())
    lado = round(H * .86)
    emblema = emblema.resize((lado, round(emblema.height * lado / emblema.width)), Image.LANCZOS)
    sombra = Image.new('RGBA', emblema.size, (0, 0, 0, 0))
    sombra.putalpha(emblema.getchannel('A').point(lambda a: int(a * .7)))
    sombra = sombra.filter(ImageFilter.GaussianBlur(14))
    x, y = 22 * S, (H - emblema.height) // 2 - 4 * S
    brillo = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(brillo).ellipse((x - 20 * S, y - 20 * S, x + lado + 20 * S, y + emblema.height + 20 * S), fill=(120, 200, 255, 90))
    im.alpha_composite(brillo.filter(ImageFilter.GaussianBlur(30)))
    im.alpha_composite(sombra, (x + 6, y + 12))
    im.alpha_composite(emblema, (x, y))
    d = ImageDraw.Draw(im)
    tx = x + lado + 18 * S
    texto_con_borde(d, (tx, 62 * S), 'Angels Online', 34 * S, (255, 255, 255, 255), ancho=4 * S)
    texto_con_borde(d, (tx + 2 * S, 106 * S), 'FOREVER', 40 * S, (255, 214, 110, 255), borde=(70, 30, 8, 255), ancho=4 * S)
    im.convert('RGB').save(DST / 'cabecera.jpg', quality=90)


BANNERS = [
    (3, .55, .4, '¡Únete a la aventura!', 'Salva Eden con tus amigos'),
    (5, .5, .35, 'Angel MOBA', 'Jiabli vs Raphael: torres, dragones y oro'),
    (7, .5, .45, 'Invita a un amigo', 'Gana 5.000 Angel Gold por cada uno'),
]


def banners():
    W, H = 560 * S, 260 * S
    for i, (n, cx, cy, titulo, sub) in enumerate(BANNERS):
        im = recorte(ilus(n), W, H, cx, cy)
        im.alpha_composite(degradado(W, H // 2, (6, 12, 40, 0), (6, 12, 40, 225)), (0, H - H // 2))
        d = ImageDraw.Draw(im)
        texto_con_borde(d, (26 * S, H - 84 * S), titulo, 30 * S, (255, 236, 160, 255))
        texto_con_borde(d, (28 * S, H - 42 * S), sub, 14 * S, (255, 255, 255, 255), ancho=3 * S)
        im.convert('RGB').save(DST / ('banner%d.jpg' % i), quality=90)


if __name__ == '__main__':
    cabecera()
    banners()
    print('hecho:', sorted(p.name for p in DST.glob('*.jpg')))
