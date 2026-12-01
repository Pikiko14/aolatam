"""Invita a un amigo (server/referidos.py, 01/12/2026): 5.000 AG al padrino, por usuario o personaje, y listado admin."""
import pathlib
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'server'))
import cuentas                  # noqa: E402
import item_mall                # noqa: E402
import referidos                # noqa: E402


def setup_function(_func=None):
    global _tmp, _original
    _tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)   # item_mall.saldo deja la conexion abierta
    _original = (cuentas.BASE, cuentas.DB_PATH, cuentas.BACKUPS_DIR, cuentas.ARCHIVO, cuentas._notificar_cambio)
    cuentas.BASE = pathlib.Path(_tmp.name)
    cuentas.DB_PATH = cuentas.BASE / 'cuentas.db'
    cuentas.BACKUPS_DIR = cuentas.BASE / 'backups'
    cuentas.ARCHIVO = cuentas.BASE / 'cuentas.json'
    cuentas._notificar_cambio = lambda *a, **k: None
    cuentas._init_db()


def teardown_function(_func=None):
    (cuentas.BASE, cuentas.DB_PATH, cuentas.BACKUPS_DIR, cuentas.ARCHIVO, cuentas._notificar_cambio) = _original
    _tmp.cleanup()


def _personaje(usuario, nombre):
    con = cuentas._get_conn()
    con.execute("INSERT INTO personajes (usuario, char_id, ranura, nombre, datos) VALUES (?, 1, 0, ?, '{}')",
                (usuario, nombre))
    con.commit()
    con.close()


def test_el_padrino_cobra_5000_ag_por_amigo():
    cuentas.reservar_usuario('Padrino', 'clave1')
    antes = item_mall.saldo('Padrino')
    cuentas.reservar_usuario('Amigo1', 'clave2')
    assert referidos.registrar('Amigo1', referidos.resolver('padrino'), '1.1.1.1') == (True, '')
    assert item_mall.saldo('Padrino') == antes + referidos.PREMIO_AG
    info = referidos.de_usuario('Padrino')
    assert [f['usuario'] for f in info['invitados']] == ['Amigo1'] and info['ag'] == 5000
    assert referidos.de_usuario('Amigo1')['invitado_por'] == 'Padrino'


def test_se_puede_invitar_con_el_nombre_del_personaje():
    cuentas.reservar_usuario('Padrino', 'clave1')
    _personaje('Padrino', 'Hullaloka')
    assert referidos.resolver('hullaloka') == 'Padrino'
    assert referidos.resolver('NoExiste') is None


def test_misma_ip_no_cobra_dos_veces_y_no_se_repite():
    cuentas.reservar_usuario('Padrino', 'clave1')
    antes = item_mall.saldo('Padrino')
    for n in ('A1', 'A2'):
        cuentas.reservar_usuario(n, 'clave')
    assert referidos.registrar('A1', 'Padrino', '9.9.9.9') == (True, '')
    assert referidos.registrar('A2', 'Padrino', '9.9.9.9') == (True, 'misma_ip')
    assert referidos.registrar('A1', 'Padrino', '8.8.8.8') == (False, 'ya')
    assert referidos.registrar('Padrino', 'Padrino', '7.7.7.7') == (False, 'propio')
    assert item_mall.saldo('Padrino') == antes + referidos.PREMIO_AG


def test_listado_admin_trae_todas_las_cuentas_y_su_padrino():
    cuentas.reservar_usuario('Padrino', 'clave1')
    cuentas.reservar_usuario('Amigo1', 'clave2')
    cuentas.reservar_usuario('Suelto', 'clave3')
    referidos.registrar('Amigo1', 'Padrino', '1.1.1.1')
    r = referidos.listado_admin()
    por = {c['usuario']: c for c in r['cuentas']}
    assert r['total'] == 3 and r['referidas'] == 1
    assert por['Amigo1']['referidor'] == 'Padrino' and por['Amigo1']['premio'] == 5000
    assert por['Suelto']['referidor'] is None
    assert por['Padrino']['invitados'] == 1
    assert [c['usuario'] for c in referidos.listado_admin('padrino')['cuentas']] in (['Amigo1', 'Padrino'],
                                                                                      ['Padrino', 'Amigo1'])
