"""Resoluciones grandes en angel.dat (30/11/2026): "se crashea al seleccionarlas" -> "arreglalo".

Medido con capstone sobre parches/juego/angel.dat (base 0x400000):

* El dibujo de bajo nivel acepta hasta 2048 x 1600 (0x76E4A0 lo recorta ahi) y sus tablas de filas son de 4096.
* LA VISTA DEL MAPA (clase de 0x56DB10, la [+0x3C8] del juego) guarda un puntero por fila de su bufer de 16 bits
  (0x56DFE0: w*h, relleno de 0x7FFF) en una tabla FIJA DENTRO DEL OBJETO, de +0x1048 a +0x20C8: 0x420 = 1056 filas
  (el constructor pone a cero justo esas, 0x56DC22). Con 1080 de alto (1088 redondeado a 32) se sale y pisa los
  campos de detras; +0x20E8 es la tabla de filas de su rejilla de bits, que pasaba a apuntar al bufer blanco: el
  crash de 0x4B1190 con la fila 0x7FFF7FFF ("se crashea al seleccionarlas") y la basura al arrancar en 1920 x 1080.
* La tabla se usa en cuatro sitios (el cuarto, 0x56E08B, la registra sin margen al acabar de llenarla): 0x56E082 la llena (eax = objeto, edx = fila, ecx = puntero), 0x56DF92 se la da a la
  superficie del tamano de la pantalla ([+0x1044]; 0x6E0690 la guarda en su +0x6C y escribe ahi sus filas) y 0x56DFB8
  pasa su direccion, corrida por el margen, al dibujo (edx = objeto, ecx = -margen -> 0x75B7D0 = 0x76E4F0, que la
  guarda en 0xB037FC). Sin el segundo la superficie seguia escribiendo en la tabla vieja y el dibujo leia filas a cero
  (crash en 0x7840EE con EBX = 0, la segunda prueba).

EL ARREGLO: la tabla va a memoria propia de FILAS filas (y CABEZA de colchon delante para el margen), reservada la
primera vez con el malloc del juego (0x80B500) y a cero; su direccion se guarda en +0x1048, la primera casilla de la
tabla vieja, que ya no se usa (el constructor la deja a cero). Los cuatro sitios saltan a la seccion .aolatr.

    python tools/parche_resolucion_exe.py <angel.dat de entrada> <salida>
    python tools/parche_resolucion_exe.py <angel.dat> --ver
"""
import argparse
import pathlib
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from parche_canal_lua import _alinear, _base, _off, _rel, _secciones  # noqa: E402
from parche_tooltip_verde import _Asm  # noqa: E402

NOMBRE_SECCION = b'.aolatr\0'
LLENA_EN, LLENA_ORIGINAL, LLENA_SIGUE = 0x56E082, bytes.fromhex('898c9048100000'), 0x56E089
DIBUJO_EN, DIBUJO_ORIGINAL, DIBUJO_SIGUE = 0x56DFB8, bytes.fromhex('8d848a48100000'), 0x56DFBF
SUP_EN, SUP_ORIGINAL, SUP_SIGUE = 0x56DF92, bytes.fromhex('8b4de081c14810000051'), 0x56DF9C   # ecx=obj+0x1048; push
# 0x56DFE0, al acabar de llenar, tambien registra la tabla (sin margen) en el dibujo: sin este cuarto gancho 0xB037FC
# apuntaba a +0x1048 del objeto (la casilla con el puntero nuevo y detras la tabla vieja a cero), el crash de 0x7840EE
# que se vio con espia.py incluso en 1280 x 800.
FIN_EN, FIN_ORIGINAL, FIN_SIGUE = 0x56E08B, bytes.fromhex('8b4df081c14810000051'), 0x56E095
CAMPO = 0x1048
MALLOC = 0x80B500
FILAS = 8192
# LA SUPERFICIE DE LA PANTALLA (clase 0x6DFBA0, la [+0x1044] de la vista) tiene OTRA tabla fija de 0x420 filas, en su
# +0x70, que llenan 0x6E0530 y 0x6E0610 con tantas filas como alto tiene. Con 1080 de alto escribia detras del objeto
# (0x10F0 bytes, reservado en 0x56DF13) y rompia el monton: el cuelgue al hablar, el crash al liberar la superficie
# (0x6DFC8B, en ntdll) y la tabla de mensajes pisada (eip 0x21 con el 0x01A0) del 30/11/2026. Se reserva con sitio
# para FILAS filas y el constructor las pone todas a cero.
SUP_TAM_EN, SUP_TAM_ORIGINAL = 0x56DF13, bytes.fromhex('68f0100000')
SUP_CERO_EN, SUP_CERO_ORIGINAL = 0x6DFC4E, bytes.fromhex('817dfc20040000')
# LAS CAPAS DE BALDOSAS DEL MAPA (02/12/2026, crash en el Graduation Palace en 1920 x 1080, 0x49964F/0x499656): 0x499BD0
# y 0x4989D0 recorren las baldosas que caben en la vista y leen la fila [mapa+0x150D4][fila] columna*7 sin mirar si
# la fila (< [+0x4C]) o la columna (< [+0x48]) estan dentro del mapa (0x499740 si lo mira). Con una vista mas grande
# que el mapa se salian y la baldosa basura (0xFFFF o una sin cargar) reventaba en 0x499640. Ahora se salta.
CAPA1_EN, CAPA1_ORIGINAL, CAPA1_SIGUE, CAPA1_FUERA = 0x499C9C, bytes.fromhex('8d55e8528b45c8'), 0x499CA3, 0x499C72
CAPA2_EN, CAPA2_ORIGINAL, CAPA2_SIGUE, CAPA2_FUERA = 0x498A1B, bytes.fromhex('8d55d0528b45cc'), 0x498A22, 0x4989FA
CABEZA = 64
RELLENO = 16384         # bytes de la fila de relleno (8192 pixeles; las filas apuntan a su mitad)


def lleva_el_parche(d) -> bool:
    return any(s['nombre'] == NOMBRE_SECCION for s in _secciones(d)[2])


def _codigo(va):
    a = _Asm(va)
    total = FILAS + CABEZA
    # --- tabla_de(objeto) -> eax = tabla (cdecl; no toca ecx, edx ni edi)
    a.et('tabla_de')
    a.b('8b442404 8b80'); a.c += struct.pack('<I', CAMPO)          # mov eax,[esp+4]; mov eax,[eax+0x1048]
    a.b('85c0 75'); a.rel8('tiene')                                  # test eax,eax; jnz tiene
    # Una sola reserva: la tabla y detras la FILA DE RELLENO (0x7FFF, "nada delante", como el bufer de 0x56DFE0).
    # Todas las filas empiezan apuntando a su mitad: la superficie solo reescribe las filas que cambian y el original
    # nunca vaciaba su tabla, asi que una fila a cero hacia caer el dibujo (0x7840EE, ebx = 0, visto con espia.py en
    # 1280 x 800: 1165 de 1280 filas a cero).
    a.b('51 52 57')                                                  # push ecx; push edx; push edi
    a.b('68'); a.c += struct.pack('<I', total * 4 + RELLENO)         # push bytes
    a.call(MALLOC)
    a.b('83c404')                                                    # add esp,4
    a.b('85c0 74'); a.rel8('sin')                                    # test eax,eax; jz sin
    a.b('8bf8 50')                                                   # mov edi,eax; push eax
    a.b('8d90'); a.c += struct.pack('<I', total * 4)                 # lea edx,[eax+tabla] (la fila de relleno)
    a.b('57 8bfa b9'); a.c += struct.pack('<I', RELLENO // 4)        # push edi; mov edi,edx; mov ecx,n
    a.b('b8ff7fff7f f3ab 5f')                                        # mov eax,0x7fff7fff; rep stosd; pop edi
    a.b('8d82'); a.c += struct.pack('<I', RELLENO // 2)              # lea eax,[edx+mitad]
    a.b('b9'); a.c += struct.pack('<I', total)                       # mov ecx,total
    a.b('f3ab 58')                                                   # rep stosd; pop eax
    a.b('05'); a.c += struct.pack('<I', CABEZA * 4)                  # add eax,CABEZA*4
    a.b('8b4c2410 8981'); a.c += struct.pack('<I', CAMPO)            # mov ecx,[esp+0x10]; mov [ecx+0x1048],eax
    a.et('sin')
    a.b('5f 5a 59')                                                  # pop edi; pop edx; pop ecx
    a.et('tiene')
    a.b('c3')
    # --- gancho 1: llenar la fila edx del objeto eax con ecx
    a.et('llena')
    a.b('50 51 52 50')                                               # push eax; push ecx; push edx; push eax
    a.b('e8'); a.rel32('tabla_de')
    a.b('83c404 5a 59')                                              # add esp,4; pop edx; pop ecx
    a.b('85c0 74 03')                                                # test eax,eax; jz +3 (sin memoria: no escribe)
    a.b('890c90')                                                    # mov [eax+edx*4],ecx
    a.b('58')                                                        # pop eax
    a.jmp(LLENA_SIGUE)
    # --- gancho 2: eax = tabla del objeto edx corrida ecx filas (ecx = -margen)
    a.et('dibujo')
    a.b('51 52 52')                                                  # push ecx; push edx; push edx
    a.b('e8'); a.rel32('tabla_de')
    a.b('83c404 5a 59')                                              # add esp,4; pop edx; pop ecx
    a.b('8d0488')                                                    # lea eax,[eax+ecx*4]
    a.jmp(DIBUJO_SIGUE)
    # --- gancho 3: push tabla del objeto [ebp-0x20], para la superficie de la pantalla
    a.et('sup')
    a.b('ff75e0')                                                    # push [ebp-0x20]
    a.b('e8'); a.rel32('tabla_de')
    a.b('83c404 50')                                                 # add esp,4; push eax
    a.jmp(SUP_SIGUE)
    # --- gancho 4: push tabla del objeto [ebp-0x10], al registrarla en 0x56E095
    a.et('fin')
    a.b('ff75f0')                                                    # push [ebp-0x10]
    a.b('e8'); a.rel32('tabla_de')
    a.b('83c404 50')                                                 # add esp,4; push eax
    a.jmp(FIN_SIGUE)
    # --- gancho 5: 0x499C9C, baldosa (columna [ebp-0xC], fila [ebp-4]) del mapa [ebp-0x38] solo si esta dentro
    a.et('capa1')
    a.b('8b45c8 8b4df4 3b4848 0f83'); a.rel32('capa1_fuera')        # mov eax,mapa; mov ecx,col; cmp ecx,[eax+0x48]; jae
    a.b('8b4dfc 3b484c 0f83'); a.rel32('capa1_fuera')               # mov ecx,fila; cmp ecx,[eax+0x4c]; jae
    a.b('8d55e8 52')                                                 # lo que pisa el salto: lea edx,[ebp-0x18]; push edx
    a.jmp(CAPA1_SIGUE)
    a.et('capa1_fuera')
    a.jmp(CAPA1_FUERA)
    # --- gancho 6: 0x498A1B, baldosa (columna [ebp+8]+[ebp-0xC], fila [ebp+0xC]) del mapa [ebp-0x34]
    a.et('capa2')
    a.b('8b45cc 8b4d08 034df4 3b4848 0f83'); a.rel32('capa2_fuera')
    a.b('8b4d0c 3b484c 0f83'); a.rel32('capa2_fuera')
    a.b('8d55d0 52')
    a.jmp(CAPA2_SIGUE)
    a.et('capa2_fuera')
    a.jmp(CAPA2_FUERA)
    codigo = a.fin()
    return codigo, {k: a.etiquetas[k] for k in ('llena', 'dibujo', 'tabla_de', 'sup', 'fin', 'capa1', 'capa2')}


def parchear(d: bytes) -> bytes:
    if lleva_el_parche(d):
        raise SystemExit('ya lleva el parche de resoluciones')
    d = bytearray(d)
    for va, orig in ((LLENA_EN, LLENA_ORIGINAL), (DIBUJO_EN, DIBUJO_ORIGINAL), (SUP_EN, SUP_ORIGINAL),
                      (FIN_EN, FIN_ORIGINAL), (SUP_TAM_EN, SUP_TAM_ORIGINAL), (SUP_CERO_EN, SUP_CERO_ORIGINAL),
                      (CAPA1_EN, CAPA1_ORIGINAL), (CAPA2_EN, CAPA2_ORIGINAL)):
        o = _off(d, va)
        if d[o:o + len(orig)] != orig:
            raise SystemExit('%#x no es lo esperado: no es este angel.dat' % va)
    pe, tabla, secs = _secciones(d)
    opt = pe + 24
    al_sec = struct.unpack_from('<I', d, opt + 32)[0]
    al_arch = struct.unpack_from('<I', d, opt + 36)[0]
    tam_cab = struct.unpack_from('<I', d, opt + 60)[0]
    cab_nueva = tabla + 40 * len(secs)
    if cab_nueva + 40 > tam_cab or any(d[cab_nueva:cab_nueva + 40]):
        raise SystemExit('no hay sitio para otra seccion en la cabecera')
    ultima = max(secs, key=lambda s: s['va'])
    va_rel = _alinear(ultima['va'] + max(ultima['vsz'], ultima['rsz']), al_sec)
    rptr = _alinear(len(d), al_arch)
    codigo, e = _codigo(_base(d) + va_rel)
    rsz = _alinear(len(codigo), al_arch)
    d.extend(bytes(rptr - len(d)))
    d.extend(codigo + bytes(rsz - len(codigo)))
    d[cab_nueva:cab_nueva + 40] = NOMBRE_SECCION + struct.pack('<IIIIIIHHI', len(codigo), va_rel, rsz, rptr,
                                                               0, 0, 0, 0, 0x60000020)   # codigo, leer, ejecutar
    struct.pack_into('<H', d, pe + 6, len(secs) + 1)
    struct.pack_into('<I', d, opt + 56, _alinear(va_rel + len(codigo), al_sec))       # SizeOfImage
    o = _off(d, LLENA_EN)
    d[o:o + 7] = b'\xe9' + _rel(LLENA_EN, e['llena']) + b'\x90\x90'
    o = _off(d, DIBUJO_EN)
    d[o:o + 7] = b'\xe9' + _rel(DIBUJO_EN, e['dibujo']) + b'\x90\x90'
    o = _off(d, SUP_EN)
    d[o:o + 10] = b'\xe9' + _rel(SUP_EN, e['sup']) + b'\x90' * 5
    o = _off(d, FIN_EN)
    d[o:o + 10] = b'\xe9' + _rel(FIN_EN, e['fin']) + b'\x90' * 5
    for va, et in ((CAPA1_EN, 'capa1'), (CAPA2_EN, 'capa2')):
        o = _off(d, va)
        d[o:o + 7] = b'\xe9' + _rel(va, e[et]) + b'\x90\x90'
    o = _off(d, SUP_TAM_EN)
    d[o:o + 5] = b'\x68' + struct.pack('<I', 0x70 + FILAS * 4)          # push tamano del objeto superficie
    o = _off(d, SUP_CERO_EN)
    d[o:o + 7] = bytes.fromhex('817dfc') + struct.pack('<I', FILAS)      # cmp [ebp-4], FILAS
    return bytes(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('entrada')
    ap.add_argument('salida', nargs='?')
    ap.add_argument('--ver', action='store_true')
    a = ap.parse_args()
    d = pathlib.Path(a.entrada).read_bytes()
    if a.ver or not a.salida:
        print('lleva el parche de resoluciones' if lleva_el_parche(d) else 'no lleva el parche de resoluciones')
        return
    pathlib.Path(a.salida).write_bytes(parchear(d))
    print('escrito', a.salida)


if __name__ == '__main__':
    main()
