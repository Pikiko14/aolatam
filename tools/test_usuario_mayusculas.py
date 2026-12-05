"""05/12/2026, cobayita1 ("intenta ingresar pero se le queda negro"): cuenta registrada como "Cobayita1" y entrando como
"cobayita1". La base no distingue mayusculas pero cuentas.cargar()['cuentas'] si: el personaje se guardaba y al entrar
al mundo la ranura salia vacia. El login usa ahora cuentas.nombre_registrado."""
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'server'))
import cuentas  # noqa: E402


def _base(tmp_path, monkeypatch):
    monkeypatch.setattr(cuentas, 'DB_PATH', tmp_path / 'accounts.db')
    monkeypatch.setattr(cuentas, '_notificar_cambio', lambda **kw: None)
    with sqlite3.connect(cuentas.DB_PATH) as c:
        c.execute('CREATE TABLE cuentas(usuario TEXT PRIMARY KEY COLLATE NOCASE, password TEXT)')
        c.execute('CREATE TABLE personajes(usuario TEXT COLLATE NOCASE,char_id INTEGER,ranura INTEGER,nombre TEXT,'
                  'datos TEXT,PRIMARY KEY(usuario,ranura))')
        c.execute("INSERT INTO cuentas (usuario, password) VALUES ('Cobayita1', '')")


def test_el_nombre_es_el_de_la_base(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    assert cuentas.nombre_registrado('cobayita1') == 'Cobayita1'
    assert cuentas.nombre_registrado('COBAYITA1') == 'Cobayita1'
    assert cuentas.nombre_registrado('nadie') == 'nadie'


def test_el_personaje_creado_se_encuentra_al_entrar(tmp_path, monkeypatch):
    _base(tmp_path, monkeypatch)
    usuario = cuentas.nombre_registrado('cobayita1')
    cuentas.guardar_personaje_nuevo(usuario, {'nombre': 'Cobayita', 'ranura': 0})
    cuenta = cuentas.cargar()['cuentas'].get(usuario) or {}
    assert [(x['ranura'], x['nombre']) for x in cuenta.get('personajes', [])] == [(0, 'Cobayita')]
    # y con lo que se escribio, sin pasar por nombre_registrado, no se encontraba (el fallo)
    assert 'cobayita1' not in cuentas.cargar()['cuentas']
