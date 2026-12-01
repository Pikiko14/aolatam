"""Lista de botin del monstruo (server/botin_ventana.py, 01/12/2026): la bolsa junto a la vida del mob."""
import pathlib
import struct
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'server'))
import botin_ventana            # noqa: E402
import canal_lua                # noqa: E402
import combate                  # noqa: E402


class Ses:
    def __init__(self):
        self.enviados = []
        self.personaje = type('P', (), {'nombre': 'Prueba', 'buffs': {}})()

    def enviar(self, *p):
        self.enviados.extend(p)


class Mob:
    def __init__(self, npc_type, nombre, nivel):
        self.npc_type, self.nombre, self.nivel = npc_type, nombre, nivel


def _lua(paquete):
    assert paquete[:2] == struct.pack('<H', canal_lua.OPCODE)
    return paquete[2:].rstrip(b'\0').decode('latin1')


def test_las_probabilidades_siguen_las_reglas_del_drop():
    filas = combate.tabla_botin(207, 'Fane Priest', 61)
    assert filas and all(0 < p <= 1 for _i, _c, p in filas)
    assert [p for _i, _c, p in filas] == sorted((p for _i, _c, p in filas), reverse=True)


def test_la_bolsa_abre_la_lista_del_ultimo_monstruo_seleccionado():
    ses, m = Ses(), Mob(207, 'Fane Priest', 61)
    botin_ventana.seleccionar(ses, m)
    assert botin_ventana.procesar(ses, struct.pack('<BII', 182, 1, 0))
    texto = _lua(ses.enviados[-1])
    assert texto.startswith('BotinAbrir("Fane Priest  Lv. 61"') and '%' in texto and 'Gold: ' in texto
    titulo, sub, pie, filas = botin_ventana.datos(ses, m)
    assert filas and filas[0][3] == 100 and isinstance(filas[0][0], int)


def test_sin_monstruo_seleccionado_avisa():
    ses = Ses()
    assert botin_ventana.procesar(ses, struct.pack('<BII', 182, 1, 0))
    assert ses.enviados and ses.enviados[-1][:2] != struct.pack('<H', canal_lua.OPCODE)


def test_otro_comando_no_es_suyo():
    assert not botin_ventana.procesar(Ses(), struct.pack('<BII', 168, 1, 0))


def test_porcentajes_legibles():
    assert botin_ventana._pct(1.0) == '100%'
    assert botin_ventana._pct(0.125) == '12.5%'
    assert botin_ventana._pct(0.001) == '0.10%'
    assert botin_ventana._pct(0.00001) == '<0.01%'
