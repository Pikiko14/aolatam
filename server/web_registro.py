"""Servidor HTTP chico para la web: comprobar nombres de cuenta y crear cuentas con su contrasena.

LA CONTRASENA DE LA WEB ES LA DEL JUEGO. El cliente manda la suya cifrada con Blowfish y una clave fija
(server/clave_cliente.py, descifrado el 31/10/2026); el servidor la descifra y la compara con el PBKDF2 que
se guarda aqui al crear la cuenta (cuentas.contrasena_hash). Antes no se sabia descifrar y la web solo
reservaba el nombre: la contrasena quedaba fijada en el primer ingreso del juego.

Expone, solo en 127.0.0.1 (nginx hace de proxy_pass en /api/cuenta/*):

    GET  /api/cuenta/disponible?usuario=X[&lang=es]      -> {"disponible": true/false, "motivo": "..."}
    POST /api/cuenta/registrar {"usuario": X, "password": P, "confirmar": P[, "referido": quien te invito][, "lang": "es"]}
                                                         -> {"ok": true/false, "mensaje": "..."}
    GET  /api/cuenta/estado                              -> {"version": "0.0.0.N", "noticias": [{fecha, titulo, texto}]}

La web es bilingue (tools/web_sitio/i18n.js): los mensajes salen en ingles, o en espanol con lang=es.

    python server/web_registro.py            # puerto 8281 (AO_WEB_REGISTRO_PUERTO lo cambia)
"""
import json
import logging
import os
import pathlib
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import cuentas
import panel_web
import referidos

log = logging.getLogger('web_registro')

PUERTO = int(os.environ.get('AO_WEB_REGISTRO_PUERTO', '8281'))
USUARIO_VALIDO = re.compile(r'^[A-Za-z][A-Za-z0-9_]{3,15}$')


# Lo que el cliente de Windows puede mandar: ASCII visible sin espacios (clave_cliente.contrasena), y su campo
# de contrasena no admite mas de 16.
CONTRASENA_VALIDA = re.compile(r'^[\x21-\x7e]{4,16}$')


# (ingles, espanol)
MENSAJES = {
    'sin_usuario': ('Enter a username.', 'Escribe un nombre de usuario.'),
    'usuario_malo': ('4 to 16 characters: start with a letter and use only letters, numbers and underscores.',
                     'De 4 a 16 caracteres: empieza por una letra y usa solo letras, números y guion bajo.'),
    'sin_contrasena': ('Enter a password.', 'Escribe una contraseña.'),
    'contrasena_mala': ('The password must be 4 to 16 characters, with no spaces or accented letters.',
                        'La contraseña debe tener de 4 a 16 caracteres, sin espacios ni acentos.'),
    'no_coinciden': ("The passwords don't match.", 'Las contraseñas no coinciden.'),
    'ocupado': ('That username is already taken.', 'Ese usuario ya existe.'),
    'ocupado_otro': ('That username is already taken. Try another one.', 'Ese usuario ya existe. Prueba con otro.'),
    'invalida': ('Invalid request.', 'Petición inválida.'),
    'creada': ('Account "%s" created! Download the game and log in with your username and password.',
               '¡Cuenta "%s" creada! Descarga el juego y entra con tu usuario y tu contraseña.'),
    'sin_referido': ('Nobody is called "%s". Check the name of the friend who invited you, or leave it empty.',
                     'No hay nadie llamado "%s". Revisa el nombre del amigo que te invitó o déjalo vacío.'),
}


def _msg(clave: str, lang: str = 'en') -> str:
    return MENSAJES[clave][1 if lang == 'es' else 0]


def _validar(usuario: str, lang: str = 'en'):
    if not usuario:
        return _msg('sin_usuario', lang)
    if not USUARIO_VALIDO.fullmatch(usuario):
        return _msg('usuario_malo', lang)
    return None


def _validar_contrasena(pw: str, confirmar: str, lang: str = 'en'):
    if not pw:
        return _msg('sin_contrasena', lang)
    if not CONTRASENA_VALIDA.fullmatch(pw):
        return _msg('contrasena_mala', lang)
    if pw != confirmar:
        return _msg('no_coinciden', lang)
    return None



RAIZ = pathlib.Path(__file__).resolve().parent.parent
NOTICIAS_PUBLICAS = 8


def estado_publico() -> dict:
    """Para la portada de la web (13/11/2026): la version del parche y las ultimas noticias del launcher
    (data/noticias.json, las mismas que salen en AngelsLauncher), para que la web no tenga que copiarlas a mano.
    GET /api/cuenta/estado (va por el proxy_pass de /api/cuenta/ que ya tiene nginx)."""
    salida = {'version': '', 'noticias': []}
    try:
        salida['version'] = str(json.loads((RAIZ / 'parches' / 'version.json').read_text(encoding='utf-8')).get('version') or '')
    except (OSError, ValueError):
        pass
    try:
        noticias = json.loads((RAIZ / 'data' / 'noticias.json').read_text(encoding='utf-8'))
        salida['noticias'] = [{'fecha': str(n.get('fecha') or ''), 'titulo': str(n.get('titulo') or ''),
                               'texto': str(n.get('texto') or '')}
                              for n in noticias[:NOTICIAS_PUBLICAS] if isinstance(n, dict)]
    except (OSError, ValueError):
        pass
    return salida

class Handler(BaseHTTPRequestHandler):
    server_version = 'AngelsOnlineWebRegistro/1.0'

    def log_message(self, fmt, *args):
        log.info('%s - %s', self.address_string(), fmt % args)

    def _json(self, codigo: int, cuerpo: dict, cabeceras: dict = None):
        datos = json.dumps(cuerpo, ensure_ascii=False).encode('utf-8')
        self.send_response(codigo)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(datos)))
        if self.path.startswith('/api/panel/'):
            # El back office (panel_web): con cookie de sesion, sin CORS abierto y sin cache.
            self.send_header('Cache-Control', 'no-store')
        else:
            self.send_header('Access-Control-Allow-Origin', '*')
        for k, v in (cabeceras or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        ruta = urlsplit(self.path)
        if ruta.path.startswith('/api/panel/'):
            return panel_web.atender(self, 'GET', ruta.path, parse_qs(ruta.query))
        if ruta.path == '/api/cuenta/estado':
            return self._json(200, estado_publico())
        if ruta.path != '/api/cuenta/disponible':
            return self._json(404, {'error': 'no encontrado'})
        consulta = parse_qs(ruta.query)
        usuario = (consulta.get('usuario') or [''])[0].strip()
        lang = (consulta.get('lang') or ['en'])[0]
        error = _validar(usuario, lang)
        if error:
            return self._json(200, {'disponible': False, 'motivo': error})
        libre = cuentas.usuario_disponible(usuario)
        self._json(200, {'disponible': libre, 'motivo': '' if libre else _msg('ocupado', lang)})

    def do_POST(self):
        ruta = urlsplit(self.path)
        if ruta.path.startswith('/api/panel/'):
            return panel_web.atender(self, 'POST', ruta.path, parse_qs(ruta.query))
        if ruta.path != '/api/cuenta/registrar':
            return self._json(404, {'error': 'no encontrado'})
        largo = int(self.headers.get('Content-Length') or 0)
        if largo <= 0 or largo > 4096:
            return self._json(400, {'ok': False, 'mensaje': _msg('invalida')})
        try:
            cuerpo = json.loads(self.rfile.read(largo).decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {'ok': False, 'mensaje': _msg('invalida')})
        if not isinstance(cuerpo, dict):
            return self._json(400, {'ok': False, 'mensaje': _msg('invalida')})
        lang = str(cuerpo.get('lang', 'en'))
        usuario = str(cuerpo.get('usuario', '')).strip()
        pw, confirmar = str(cuerpo.get('password', '')), str(cuerpo.get('confirmar', ''))
        error = _validar(usuario, lang) or _validar_contrasena(pw, confirmar, lang)
        if error:
            return self._json(200, {'ok': False, 'mensaje': error})
        # Invita a un amigo (referidos.py): quien te invito, por usuario o personaje. Se comprueba antes de crear la
        # cuenta para que un nombre mal escrito no se pierda; vacio = nadie.
        texto_ref = str(cuerpo.get('referido', '')).strip()[:32]
        padrino = None
        if texto_ref:
            padrino = referidos.resolver(texto_ref)
            if not padrino or padrino.lower() == usuario.lower():
                return self._json(200, {'ok': False, 'mensaje': _msg('sin_referido', lang) % texto_ref})
        # El AG inicial de la cuenta nueva lo pone un disparador de la base con la cantidad de item_mall.json: se
        # revisa antes de crear la cuenta por si la cantidad cambio (01/12/2026: 10.000 en vez de 1.000.000).
        try:
            import item_mall
            with cuentas._LOCK:
                con = cuentas._get_conn()
                try:
                    item_mall._schema(con)
                    con.commit()
                finally:
                    con.close()
        except Exception:
            log.exception('no se pudo revisar el AG inicial del Item Mall')
        nuevo = cuentas.reservar_usuario(usuario, pw)
        if not nuevo:
            return self._json(200, {'ok': False, 'mensaje': _msg('ocupado_otro', lang)})
        log.info('cuenta creada desde la web: %s%s', usuario, ' (invitado por %s)' % padrino if padrino else '')
        if padrino:
            try:
                referidos.registrar(usuario, padrino, self.headers.get('X-Real-IP') or self.client_address[0])
            except Exception:
                log.exception('no se pudo apuntar el referido de %s', usuario)
        self._json(200, {'ok': True, 'mensaje': _msg('creada', lang) % usuario})


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(name)s] %(levelname)s: %(message)s')
    srv = ThreadingHTTPServer(('127.0.0.1', PUERTO), Handler)
    log.info('escuchando en 127.0.0.1:%d (pensado para un proxy_pass de nginx en /api/cuenta/)', PUERTO)
    srv.serve_forever()


if __name__ == '__main__':
    main()
