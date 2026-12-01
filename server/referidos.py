"""Invita a un amigo (01/12/2026): "invita 1 amigo a jugar y gana 5k de angel gold por amigo invitado y registrado con tu
nombre; en la web la opcion de referido al registrar y que el admin pueda listar todas las cuentas y quien las refiere".

Al crear la cuenta en la web (web_registro.py) se puede poner quien te invito: su usuario o el nombre de uno de sus
personajes. Se guarda en la tabla `referidos` (una fila por cuenta invitada) y el que invito cobra PREMIO_AG de Angel Gold
en su cartera del Item Mall (item_mall_wallet, la misma que usa el panel para dar AG), con su movimiento 'referido:...'.

Contra cuentas falsas: una misma IP solo hace cobrar al mismo padrino MAX_POR_IP veces (las demas quedan apuntadas pero
sin premio, motivo 'misma_ip'), y nadie se puede invitar a si mismo.

    registrar(usuario_nuevo, texto_referido, ip)  -> (ok, motivo)      lo llama el registro, DESPUES de crear la cuenta
    resolver(texto)                               -> usuario o None   usuario o personaje
    de_usuario(usuario)                           -> {'invitados': [...], 'ag': total}   para "Mi cuenta"
    listado_admin(q)                              -> [{usuario, creado_en, referidor, premio, personajes}, ...]
"""
import logging
import secrets
import time

import cuentas

log = logging.getLogger('referidos')

PREMIO_AG = 5000
MAX_POR_IP = 1                 # cuentas invitadas desde la misma IP que hacen cobrar al mismo padrino


def _tabla(con):
    con.execute('CREATE TABLE IF NOT EXISTS referidos (usuario TEXT PRIMARY KEY COLLATE NOCASE, '
                'referidor TEXT NOT NULL COLLATE NOCASE, fecha REAL, ip TEXT, premio INTEGER NOT NULL DEFAULT 0, '
                'motivo TEXT)')


def resolver(texto):
    """El usuario de la cuenta que invita: por nombre de cuenta o de personaje. None si no existe."""
    texto = (texto or '').strip()
    if not texto:
        return None
    with cuentas._LOCK:
        con = cuentas._get_conn()
        try:
            fila = con.execute('SELECT usuario FROM cuentas WHERE usuario = ?', (texto,)).fetchone()
        finally:
            con.close()
    if fila:
        return fila[0]
    pj = cuentas.personaje_por_nombre(texto)
    return pj[0] if pj else None


def registrar(usuario, referidor, ip=''):
    """Apunta que `usuario` (recien creado) lo invito `referidor` (ya resuelto) y paga el premio. (ok, motivo)."""
    if not usuario or not referidor or usuario.lower() == referidor.lower():
        return False, 'propio'
    import item_mall
    with cuentas._LOCK:
        con = cuentas._get_conn()
        try:
            con.execute('BEGIN IMMEDIATE')
            _tabla(con)
            if con.execute('SELECT 1 FROM referidos WHERE usuario = ?', (usuario,)).fetchone():
                con.rollback()
                return False, 'ya'
            misma_ip = 0
            if ip:
                misma_ip = con.execute('SELECT COUNT(*) FROM referidos WHERE referidor = ? AND ip = ? AND premio > 0',
                                       (referidor, ip)).fetchone()[0]
            premio = PREMIO_AG if misma_ip < MAX_POR_IP else 0
            motivo = '' if premio else 'misma_ip'
            con.execute('INSERT INTO referidos (usuario, referidor, fecha, ip, premio, motivo) VALUES (?,?,?,?,?,?)',
                        (usuario, referidor, time.time(), ip or '', premio, motivo))
            if premio:
                item_mall._schema(con)
                item_mall._wallet(con, referidor)
                con.execute('UPDATE item_mall_wallet SET ag = ag + ? WHERE usuario = ?', (premio, referidor))
                con.execute('INSERT INTO item_mall_movimientos (id, usuario, delta, motivo, referencia, fecha) '
                            'VALUES (?,?,?,?,?,?)',
                            ('referido:%s' % secrets.token_hex(8), referidor, premio, 'referido:%s' % usuario, None,
                             time.time()))
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()
    log.info('referido: %s invitado por %s (premio %d AG%s)', usuario, referidor, premio,
             ', ' + motivo if motivo else '')
    return True, motivo


def de_usuario(usuario):
    """A quien invito esta cuenta y cuanto AG le dio. Para el panel del jugador."""
    with cuentas._LOCK:
        con = cuentas._get_conn()
        try:
            _tabla(con)
            filas = con.execute('SELECT usuario, fecha, premio FROM referidos WHERE referidor = ? ORDER BY fecha DESC',
                                (usuario,)).fetchall()
            por = con.execute('SELECT referidor FROM referidos WHERE usuario = ?', (usuario,)).fetchone()
        finally:
            con.close()
    return {'invitados': [{'usuario': u, 'fecha': f, 'premio': int(p or 0)} for u, f, p in filas],
            'ag': sum(int(p or 0) for _u, _f, p in filas), 'premio': PREMIO_AG,
            'invitado_por': por[0] if por else None}


def listado_admin(q='', limite=2000):
    """Todas las cuentas (las mas nuevas primero) con quien las invito y cuantos personajes tienen. `q` filtra por
    usuario o padrino."""
    q = (q or '').strip()
    with cuentas._LOCK:
        con = cuentas._get_conn()
        try:
            _tabla(con)
            sql = ('SELECT c.usuario, c.creado_en, r.referidor, r.premio, r.motivo, '
                   '(SELECT COUNT(*) FROM personajes p WHERE p.usuario = c.usuario), '
                   '(SELECT COUNT(*) FROM referidos r2 WHERE r2.referidor = c.usuario) '
                   'FROM cuentas c LEFT JOIN referidos r ON r.usuario = c.usuario ')
            args = ()
            if q:
                sql += 'WHERE c.usuario LIKE ? OR r.referidor LIKE ? '
                args = ('%' + q + '%', '%' + q + '%')
            sql += 'ORDER BY c.creado_en DESC, c.usuario LIMIT ?'
            filas = con.execute(sql, args + (int(limite),)).fetchall()
            total = con.execute('SELECT COUNT(*) FROM cuentas').fetchone()[0]
            con_ref = con.execute('SELECT COUNT(*) FROM referidos').fetchone()[0]
        finally:
            con.close()
    return {'total': total, 'referidas': con_ref,
            'cuentas': [{'usuario': u, 'creado_en': str(c or ''), 'referidor': rf, 'premio': int(pr or 0),
                         'motivo': mo or '', 'personajes': n, 'invitados': inv}
                        for u, c, rf, pr, mo, n, inv in filas]}
