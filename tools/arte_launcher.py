"""Las imagenes del launcher (02/12/2026, "ajusta nuestro cliente agregando el link de la web, discord y rehaz las imagenes").

Todo sale del arte propio de la web (tools/web_sitio/assets) y va dentro del exe (tools/compilar_launcher.py mete todos los
launcher/*.jpg como recursos; launcher/Ventana.cs los pinta). Al doble del tamano en pantalla, el exe los escala:

    cabecera.jpg        la franja de arriba (980x250): ilustracion + logo Angels Online Forever
    mini0..6.jpg        las miniaturas de las noticias (84x54), una por noticia, rotando
    banner0..2.jpg      el carrusel de abajo a la derecha (442x110), con su texto pintado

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


def cabecera():
    W, H = 980 * S, 250 * S
    im = recorte(ilus(1), W, H, cx=.5, cy=.42)
    # que el logo se lea: un velo azul suave en el centro y oscuro abajo (alli van servidor y version)
    velo = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dv = ImageDraw.Draw(velo)
    dv.ellipse((W * .27, -H * .25, W * .73, H * 1.15), fill=(10, 20, 70, 120))
    velo = velo.filter(ImageFilter.GaussianBlur(60))
    im.alpha_composite(velo)
    im.alpha_composite(degradado(W, H // 3, (8, 14, 40, 0), (8, 14, 40, 235)), (0, H - H // 3))
    logo = Image.open(ARTE / 'logo-forever.webp').convert('RGBA')
    alto = round(H * .80)
    logo = logo.resize((round(logo.width * alto / logo.height), alto), Image.LANCZOS)
    sombra = Image.new('RGBA', logo.size, (0, 0, 0, 0))
    sombra.putalpha(logo.getchannel('A').point(lambda a: int(a * .7)))
    sombra = sombra.filter(ImageFilter.GaussianBlur(14))
    x, y = (W - logo.width) // 2, round(H * .04)
    im.alpha_composite(sombra, (x + 6, y + 12))
    im.alpha_composite(logo, (x, y))
    im.convert('RGB').save(DST / 'cabecera.jpg', quality=90)


MINIS = [(1, .55, .55), (2, .5, .4), (3, .45, .45), (5, .55, .4), (8, .45, .5), (7, .25, .5), (4, .5, .5)]


def minis():
    for i, (n, cx, cy) in enumerate(MINIS):
        recorte(ilus(n), 84 * S, 54 * S, cx, cy, zoom=1.6).convert('RGB').save(DST / ('mini%d.jpg' % i), quality=88)


BANNERS = [
    (3, .5, .45, '¡Únete a la aventura!', 'Salva Eden con tus amigos'),
    (5, .5, .4, 'Angel MOBA', 'Jiabli vs Raphael: torres, dragones y oro'),
    (7, .5, .45, 'Invita a un amigo', 'Gana 5.000 Angel Gold por cada uno'),
]


def banners():
    W, H = 442 * S, 110 * S
    for i, (n, cx, cy, titulo, sub) in enumerate(BANNERS):
        im = recorte(ilus(n), W, H, cx, cy)
        im.alpha_composite(degradado(W, H, (6, 12, 40, 0), (6, 12, 40, 190)))
        lado = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(lado).rectangle((0, 0, W * .62, H), fill=(6, 14, 50, 150))
        im.alpha_composite(lado.filter(ImageFilter.GaussianBlur(40)))
        d = ImageDraw.Draw(im)
        texto_con_borde(d, (28 * S, 26 * S), titulo, 25 * S, (255, 236, 160, 255))
        texto_con_borde(d, (30 * S, 64 * S), sub, 12 * S, (255, 255, 255, 255), ancho=3 * S)
        im.convert('RGB').save(DST / ('banner%d.jpg' % i), quality=90)


if __name__ == '__main__':
    cabecera()
    minis()
    banners()
    print('hecho:', sorted(p.name for p in DST.glob('*.jpg')))
