"""La tira azul de los avisos que cruzan la parte de arriba (0x0128 canal 0, ver totem_war.cartel_deslizante).

02/12/2026, "la tira azul sigue mal": a 1920x1080 la franja solo llegaba hasta x=1280. El motor la dibuja con
SHAPE\\WND01\\W069_01.SHP (data1.pak) a su ancho natural, y ese SHP mide 1280x24. Aqui se rehace igual pero de ANCHO
(la resolucion mas grande de server/lua/resoluciones.lua) en parches/extras, y entra en update27.pak con el resto.

Formato (16 bits, tipo 4): cabecera de 80 bytes [TLHS, 1, 4, 768, -1, ancho, alto, 0, 0, 2*alto, ancho*alto,
inicio de pixeles, ..., [16] = fin de las tiradas]; tabla de filas (u32 cada una); una tirada por fila de 16 bytes
(cnt, x0, off; 0, 0xFFFF, 0); 512 bytes que se copian tal cual; y los pixeles fila a fila (u16, BGR565).

    python tools/tira_avisos.py              # lee el original del cliente de C:\\AO\\Angels Online
"""
import pathlib
import re
import struct
import sys
import zlib

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'tools'))
from audit_house_visuals import index_pak  # noqa: E402

CLIENTE = pathlib.Path(r'C:\AO\Angels Online')
NOMBRE = 'shape/wnd01/w069_01.shp'
SALIDA = RAIZ / 'parches' / 'extras' / 'shape' / 'wnd01' / 'w069_01.shp'
ANCHO = 1920


def original(cliente=CLIENTE) -> bytes:
    d = (cliente / 'data1.pak').read_bytes()
    for nombre, (off, size, metodo) in index_pak(d):
        if nombre == NOMBRE:
            if d[off + 2:off + 4] == b'\x03\x04':
                n, e = struct.unpack_from('<HH', d, off + 26)
                off += 30 + n + e
            raw = d[off:off + size]
            return zlib.decompress(raw, -15) if metodo == 8 else raw
    raise SystemExit('no esta %s en data1.pak' % NOMBRE)


def ensanchar(raw: bytes, ancho: int = ANCHO) -> bytes:
    cab = list(struct.unpack_from('<20I', raw, 0))
    w, h, pix = cab[5], cab[6], cab[11]
    if cab[0] != 0x53484C54 or cab[2] != 4:
        raise SystemExit('formato inesperado: %r' % cab[:5])
    filas = [raw[pix + 2 * w * y: pix + 2 * w * (y + 1)] for y in range(h)]
    # cada fila se alarga repitiendo sus propios pixeles (es un color liso con un leve degradado vertical)
    filas = [(f * (ancho // w + 1))[:2 * ancho] for f in filas]
    tabla = 80
    tiradas = tabla + 4 * h
    medio = raw[cab[16]:pix]                      # los 512 bytes entre las tiradas y los pixeles
    nuevo_pix = tiradas + 16 * h + len(medio)
    cab[5], cab[10], cab[11], cab[16] = ancho, ancho * h, nuevo_pix, tiradas + 16 * h
    b = bytearray(struct.pack('<20I', *cab))
    b += b''.join(struct.pack('<I', tiradas + 16 * y) for y in range(h))
    b += b''.join(struct.pack('<HHIHHI', ancho, 0, nuevo_pix + 2 * ancho * y, 0, 0xFFFF, 0) for y in range(h))
    b += medio
    b += b''.join(filas)
    return bytes(b)


def main():
    raw = original()
    nuevo = ensanchar(raw)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_bytes(nuevo)
    print('escrito', SALIDA.relative_to(RAIZ), len(raw), '->', len(nuevo), 'bytes')


if __name__ == '__main__':
    main()
