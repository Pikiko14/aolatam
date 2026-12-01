"""Native mall packets; temporary accounts, no paid currency or live stock."""
import copy
import struct
import sqlite3

import pytest
from test_competiciones import world,stored
import app
import item_mall as mall

INICIAL = int(mall.datos()['initial_angel_gold'])   # el AG de una cuenta nueva (item_mall.json)


def dispatch(s,op,body=b''):
    app.Servidor.__new__(app.Servidor).manejar(s,op,None,None,'test',body)


def test_catalog_is_original_mall_not_npc_shop():
    # El usuario recorta el catalogo a mano (tools/habilitar_mall_completo.py, tools/ajustar_mall.py): Lucky Bag > Hot
    # (28) vacia desde el 31/10/2026 y Furniture (32-35) entera desde el 03/11/2026 ("en furniture quita todo").
    assert len(mall.datos()['rows'])>200 and mall.datos()['historical_rows']==475
    assert mall.datos()['historical'] and mall.datos()['purchases_enabled']
    assert mall.datos()['source'].endswith('mall.xml')
    assert {r['category'] for r in mall.datos()['rows']} >= {11,13,16,19,24,25,28}
    assert not {r['category'] for r in mall.datos()['rows']} & {32,33,34,35}


def test_catalog_has_no_event_stock_boost_stones_or_placeholder_weapon_boxes():
    rows=mall.datos()['rows'];ids={r['item'] for r in rows}
    assert not ids.intersection({81425,81426,82599,82000,82001,82002,82003,*range(9407,9417),14487,14488})
    assert {r['category'] for r in rows if r['item']==81972}=={23}
    # Same actual class bags are available in each appropriate subcategory;
    # their contained reward equipment is not automatically offered for sale.
    for i in range(80489,80496):
        assert {r['category'] for r in rows if r['item']==i}>={28,29,30}
    assert all(r.get('price_source') for r in rows if r['id']>=10000)


def test_catalog_wire_matches_native_count_and_57_byte_records():
    packet=mall.catalogo(now=2_000_000_000)
    count=struct.unpack_from('<I',packet,2)[0]
    assert packet[:2]==b'\x5f\0' and count>200
    assert len(packet)==6+57*count
    for i,r in enumerate(mall.disponibles(2_000_000_000)):
        data=struct.unpack_from('<9I11siIH',packet,6+57*i)
        assert data[:2]==(r['id'],r['item'])
        assert data[4:7]==(r['category'],r['quantity'],r['price'])
        assert len(data[9])==11 and data[9][-1]==0


def test_recent_fashion_and_bubble_sell_verified_root_bags_not_their_rewards():
    rows=mall.datos()['rows']
    assert len({r['id'] for r in rows})==len(rows)
    for item in (82270,82408,82660):
        assert {r['category'] for r in rows if r['item']==item}>={23,24,25,28}
        assert all(r.get('original_sale',{}).get('source','').startswith('https://ao.igg.com/')
                   for r in rows if r['item']==item)
    assert {r['item'] for r in rows if r['category']==40}=={82270}
    assert not {r['item'] for r in rows}&{82272,82411,82412,82413,82664,82665,82661}


def test_top_sale_uses_local_purchase_totals_across_categories_and_expires_history(world):
    s=world.player()
    by_item=lambda item,category:next(r['id'] for r in mall.disponibles()
                                    if r['item']==item and r['category']==category)
    mall.comprar(s,by_item(82408,24))
    mall.comprar(s,by_item(82270,28));mall.comprar(s,by_item(82270,40))
    top=[r for r in mall.disponibles() if r['category']==22]
    assert [r['item'] for r in top[:2]]==[82270,82408]
    assert [r['sort'] for r in top]==list(range(len(top)))
    future=[r for r in mall.disponibles(world.now[0]+31*86400) if r['category']==22]
    assert future[0]['item']==82660


def test_open_replies_with_catalog_not_fake_radar_currency(world):
    s=world.player();before=copy.deepcopy(stored(world,s))
    dispatch(s,0x012D)
    assert [p[:2] for p in s.packets]==[b'\x5f\0',b'\x61\0',b'\x62\0']
    assert s.packets[-1]==struct.pack('<HI',0x62,INICIAL)
    assert s.packets[-2]==struct.pack('<HB',0x61,0)
    assert stored(world,s)==before


@pytest.mark.parametrize('opcode',[0x012B,0x012C])
def test_invalid_buy_gift_requests_never_charge_or_create_items(world,opcode):
    s=world.player();before=copy.deepcopy(stored(world,s))
    dispatch(s,opcode,struct.pack('<IB',0xffffffff,0))
    assert stored(world,s)==before and not s.inventario
    assert mall.saldo(s.usuario)==INICIAL


@pytest.mark.parametrize('command',[20,21,22])
def test_cabinet_requests_do_not_fall_into_inventory_split(world,command):
    s=world.player(items={20:74136});before=copy.deepcopy(stored(world,s))
    dispatch(s,0x002F,struct.pack('<BII',command,20,1))
    assert stored(world,s)==before and s.inventario=={20:74136}


def test_expired_historical_promotions_are_not_listed(monkeypatch):
    expired=[dict(mall.datos()['rows'][0],end='1301010000')]
    monkeypatch.setattr(mall,'datos',lambda:{'rows':expired})
    active={r['id'] for r in mall.disponibles(2_000_000_000)}
    assert all(r['id'] not in active for r in expired)


def receipt(w,s):
    with sqlite3.connect(w.db) as con:
        return con.execute('SELECT id,item,cantidad FROM item_mall_cabinet WHERE usuario=? ORDER BY id',(s.usuario,)).fetchall()


def test_native_purchase_cabinet_claim_and_duplicate_claim(world):
    s=world.player()
    dispatch(s,0x012B,struct.pack('<IB',30590,0))
    assert mall.saldo(s.usuario)==INICIAL-35 and not s.inventario          # Double Exp Card a 35 (ajustar_mall)
    rows=receipt(world,s);assert len(rows)==1 and rows[0][1:]==(2017,1)
    dispatch(s,0x002F,struct.pack('<BII',22,rows[0][0],0xffffffff))
    assert 2017 in s.inventario.values() and receipt(world,s)==[]
    saved=copy.deepcopy(stored(world,s))
    dispatch(s,0x002F,struct.pack('<BII',22,rows[0][0],0xffffffff))
    assert stored(world,s)==saved and mall.saldo(s.usuario)==INICIAL-35


def test_gift_is_charged_to_sender_and_claimed_only_by_receiver(world):
    a,b,c=world.player(),world.player(),world.player()
    body=struct.pack('<I17s',30590,b.personaje.nombre.encode())
    dispatch(a,0x012C,body)
    rows=receipt(world,b)
    assert len(rows)==1 and mall.saldo(a.usuario)==INICIAL-35 and mall.saldo(b.usuario)==INICIAL
    with pytest.raises(mall.Rechazo):mall.retirar(c,rows[0][0])
    assert receipt(world,b)==rows
    mall.retirar(b,rows[0][0])
    assert 2017 in b.inventario.values() and not a.inventario and not c.inventario


def test_no_funds_or_missing_recipient_never_creates_delivery(world):
    s=world.player();mall.saldo(s.usuario)
    with sqlite3.connect(world.db) as con:con.execute('UPDATE item_mall_wallet SET ag=1')
    with pytest.raises(mall.Rechazo):mall.comprar(s,30590)
    assert mall.saldo(s.usuario)==1 and not receipt(world,s)
    with pytest.raises(mall.Rechazo):mall.comprar(s,30590,'MissingPlayer')
    assert mall.saldo(s.usuario)==1


def test_backfill_and_new_account_trigger_grant_once_not_on_login_or_new_character(world):
    s=world.player()
    with sqlite3.connect(world.db) as con:
        con.execute('CREATE TABLE IF NOT EXISTS cuentas(usuario TEXT PRIMARY KEY,password TEXT)')
        con.execute('INSERT INTO cuentas VALUES(?,?)',(s.usuario,''))
        assert mall.inicializar_cuentas(con)==1
        assert mall.inicializar_cuentas(con)==0
        con.execute("INSERT INTO cuentas VALUES('future','')")
    assert mall.saldo('future')==INICIAL
    assert mall.saldo(s.usuario.upper())==INICIAL
    mall.comprar(s,30590)
    with sqlite3.connect(world.db) as con:
        assert mall.inicializar_cuentas(con)==0
        assert con.execute("SELECT COUNT(*) FROM item_mall_movimientos WHERE motivo='initial'").fetchone()[0]==2
    assert mall.saldo(s.usuario)==INICIAL-35
    other=world.player();other.usuario=s.usuario
    assert mall.saldo(other.usuario)==INICIAL-35  # same account, different character


def test_full_bag_and_sql_failure_leave_entire_delivery_pending(world,monkeypatch):
    s=world.player(items={20:74136})
    ident,_=mall.comprar(s,30590)
    monkeypatch.setattr(app,'_tope_bolsa',lambda bag:20)
    before=copy.deepcopy(stored(world,s))
    with pytest.raises(mall.Rechazo):mall.retirar(s,ident)
    assert stored(world,s)==before and receipt(world,s)
    monkeypatch.setattr(app,'_tope_bolsa',lambda bag:40)
    with sqlite3.connect(world.db) as con:
        con.execute("CREATE TRIGGER fail_claim BEFORE DELETE ON item_mall_cabinet BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(sqlite3.IntegrityError):mall.retirar(s,ident)
    assert stored(world,s)==before and s.inventario=={20:74136} and receipt(world,s)


def test_purchase_sql_failure_rolls_back_gold_and_delivery(world):
    s=world.player();mall.saldo(s.usuario)
    with sqlite3.connect(world.db) as con:
        con.execute("CREATE TRIGGER fail_purchase BEFORE INSERT ON item_mall_cabinet BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(sqlite3.IntegrityError):mall.comprar(s,30590)
    assert mall.saldo(s.usuario)==INICIAL and not receipt(world,s)


def test_cabinet_wire_is_native_33_byte_record(world):
    s=world.player();ident,_=mall.comprar(s,30590)
    packet=mall.almacen(s.usuario)
    assert len(packet)==36 and packet[:3]==b'\x61\0\x01'
    assert struct.unpack_from('<IIHI',packet,3)==(ident,2017,1,35)


def test_timed_delivery_preserves_deadline_through_save_move_and_expiry(world):
    import cuentas,inventario
    s=world.player()
    row=next(r for r in mall.disponibles() if r['duration'] and not r['flags']&(0x20|0x200))
    ident,_=mall.comprar(s,row['id']);mall.retirar(s,ident)
    slot=next(iter(s.inventario));meta=s.personaje.mejoras[slot].copy()
    assert meta['mall_item']==row['item'] and meta['mall_fin']==world.now[0]+row['duration']*60
    cuentas.guardar_inventario(s.usuario,s.personaje.char_id,s.inventario,s.cantidades,s.personaje.mejoras)
    assert stored(world,s)['mejoras'][str(slot)]==meta
    pkt=inventario.actualizar_ranuras(s.personaje.char_id,[(slot,row['item'],s.cantidades[slot],None)],mejoras=s.personaje.mejoras)
    assert struct.unpack_from('<I',pkt,6+47)[0]==int(meta['mall_fin'])
    world.now[0]=meta['mall_fin']+1
    mall.caducados(s)
    assert not s.inventario and not s.personaje.mejoras


def test_cada_fila_de_una_pestana_tiene_su_propio_sort():
    """Los packs de 11/110 de Weapon y Armor copiaban el sort de la bolsa de 1 y el cliente no los pintaba."""
    import collections
    import item_mall
    sorts = collections.defaultdict(list)
    for r in item_mall.datos()['rows']:
        sorts[r['category']].append(r['sort'])
    for cat in (29, 30, 31, 32):
        assert len(set(sorts[cat])) == len(sorts[cat]), cat


def test_fuera_de_pet_y_general_lo_que_pidio_el_usuario():
    import item_mall
    filas = item_mall.datos()['rows']
    pet = {r['item'] for r in filas if r['category'] == 19}
    general = {r['item'] for r in filas if r['category'] == 11}
    assert not pet & {8643, 8644, 8645, 16982, 16073, 16074, 16241, 3451, 3452, 3453, 3454, 3465, 3466, 3467, 3468}
    assert {3460} <= pet                                     # Pet's Double EXP Card sigue
    assert not general & {23821, 23825, 10115, 10603, 9953, 10910, 4177, 4180}


def test_ningun_id_de_producto_pasa_de_32767():
    """Con ids de 36100 o 40000 el cliente no pintaba la fila: los packs x11/x110 de Weapon y Armor no salian."""
    import item_mall
    assert max(r['id'] for r in item_mall.datos()['rows']) < 32768


def test_todos_los_packs_x11_y_x110_valen_500_y_5000():
    import item_mall
    for r in item_mall.datos()['rows']:
        if r['quantity'] in (11, 110):
            assert r['price'] == {11: 500, 110: 5000}[r['quantity']], r


def test_hot_vacia_y_el_premio_principal_de_las_bolsas_al_1():
    """"todas las lucky bag ... baja el % del item de la bolsa a 1% ... las que estan en hot quitalas todas"."""
    import collections
    import random
    import bolsas
    import item_mall
    # Hot (28) solo con las Lucky Bag por clase y la de Craftsman ("deben ir en hot", 03/11/2026).
    assert {r['item'] for r in item_mall.datos()['rows'] if r['category'] == 28} == set(range(89106, 89124)) | {89127}     # sin las Lv60 ("quita los lvl 60")
    random.seed(7)
    n = 20000
    # Heavy Beastman y Light Ice Suit Bag (las de arma salieron del mall: su pestana es ahora la de las Lucky Bag por
    # clase, tools/generar_lucky_bags.py, que van con sus propios porcentajes).
    for bolsa, principal in ((9433, 9456), (9432, 9455)):
        salen = collections.Counter(bolsas.abrir(bolsa)[0] for _ in range(n))
        assert 0.006 < salen[principal] / n < 0.014, salen[principal]
        assert len(salen) == 10                                     # los otros nueve siguen saliendo


def test_el_tooltip_del_cliente_dice_1_por_ciento():
    """"no se les actualizo el texto": el cliente pinta el % con su drop.xml (tools/parche_lucky_bags.py)."""
    import pathlib
    import re
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import parche_lucky_bags as plb
    # El cliente pinta cada prob como prob / factor (no divide por la suma): con factor 100, 1 = 1% y 11 = 11%.
    fila = ('<drop 編號="4361" adv_prob1="40" factor="100" item1="9455" count1="1" prob1="10" item2="8579" '
            'count2="1" prob2="10" item3="3377" count3="1" prob3="10" />')
    nueva = plb.ajustar_fila(fila)
    probs = {int(n): int(v) for n, v in re.findall(r'\sprob(\d+)="(\d+)"', nueva)}
    assert probs[1] == 1 and sum(probs.values()) == 100 and 'factor="100"' in nueva
    assert 'adv_prob1="40"' in plb.ajustar_fila(fila)
    assert 4361 in plb.tablas()                                         # Heavy Beastman Suit Bag


def test_los_premios_de_las_bolsas_van_por_importancia():
    """"pestles hammer y ride feed un 3% (era 7%) exp card 15% nunca un item debe tener 99%": Rose Sword Bag (9417)."""
    import bolsas
    que = bolsas._cargar().get(9417) or bolsas._cargar_extra().get(9417)
    opciones = bolsas._opciones(que[1])
    probs = dict(zip((bolsas._nombre_premio(it) for it, _c, _p in opciones), bolsas.probabilidades_bolsa(opciones)))
    assert abs(sum(probs.values()) - 1) < 1e-9 and max(probs.values()) < 0.99
    assert probs['rose sword'] == 0.01
    assert abs(probs['5-star lucky enhanced pestle'] - 0.03) < 1e-9 and abs(probs['lvl 5 lucky ride feed'] - 0.03) < 1e-9
    assert abs(probs['newbie double exp card (30m)'] - 0.15) < 1e-9


def test_la_elf_wings_bag_no_da_huevos_de_elfo():
    """"el elf wing bag esta malo da puros pet": "Elf Wings Bag" entraba en el caso de la Elf Lucky Bag."""
    import inventario
    assert inventario.recompensas_caja(9420) is None                    # va por su tabla de Lucky Bag
    assert inventario.recompensas_caja(20102)[0][0] in (3396, 3397, 3398, 3399)   # la Elf Lucky Bag de verdad


def test_las_bolsas_del_mall_no_dan_scrolls_high_effect():
    """"esos scroll de 350 que no los den que den de 200": con el nivel tope en 60."""
    import random
    import bolsas
    random.seed(5)
    for bolsa in bolsas.bolsas_del_mall():
        que = bolsas._cargar().get(bolsa) or bolsas._cargar_extra().get(bolsa)
        if que and {it for it, _c, _p in bolsas._opciones(que[1])} & set(bolsas.SCROLLS_DEL_MALL):
            assert not {bolsas.abrir(bolsa)[0] for _ in range(500)} & set(bolsas.SCROLLS_DEL_MALL), bolsa


def test_las_bolsas_del_mall_dan_una_unidad_de_cada_premio():
    """"todas las lucky bag den 1 item de cada cosa"."""
    import random
    import bolsas
    random.seed(9)
    assert {bolsas.abrir(9440)[1] for _ in range(1000)} == {1}          # Heavy Knight Suit Bag: trae premios x2
    # Las de clase si dan sus cantidades (2 gemas, 10 piezas, 3 cartas): "agregales el mismo porcentaje" (03/11/2026).
    assert {bolsas.abrir(89101)[1] for _ in range(1000)} > {1}


def test_las_lucky_bag_de_clase_siguen_la_plantilla():
    """La plantilla ajustada por el usuario (03/11/2026): arma y armadura raras 1% cada una, gemas de nivel 40 al 5%,
    sin Map Piece, y Double Exp / Double Skill Exp Card en vez de la Triple; y su fila en el drop.xml del tooltip."""
    import collections
    import pathlib
    import random
    import bolsas
    import item_mall
    random.seed(3)
    n = 20000
    salen = collections.Counter(bolsas.abrir(89107) for _ in range(n))           # Lv50 Axeman Lucky Bag
    assert abs(salen[(2017, 1)] / n - 0.12) < 0.01 and abs(salen[(2018, 1)] / n - 0.12) < 0.01
    assert abs(salen[(2003, 2)] / n - 0.14) < 0.01 and not salen[(19418, 3)]
    # "que el arma sea 55 o 50, la 55 1% la 50 5%": Crystal Axe y Death God (50), War Axe y Fish Axe (55).
    assert abs((salen[(600, 1)] + salen[(608, 1)]) / n - 0.05) < 0.006
    assert abs((salen[(345, 1)] + salen[(3044, 1)]) / n - 0.01) < 0.003
    assert not [k for k in salen if k[1] == 10]                                    # sin piezas de mapa
    gemas = sum(v for (it, ct), v in salen.items() if ct == 2 and it in (3093, 3098, 3103, 3108, 3113, 3118))
    assert abs(gemas / n - 0.05) < 0.006
    filas = [r for r in item_mall.datos()['rows'] if r['item'] == 89107]
    assert not [r for r in item_mall.datos()['rows'] if r['item'] == 89101]       # la Lv60 ya no se vende
    assert sorted((r['quantity'], r['price']) for r in filas) == [(1, 50), (11, 500), (110, 5000)]
    drop = (pathlib.Path(__file__).resolve().parent.parent / 'parches' / 'extras' / 'setting' / 'eng' / 'drop.xml')
    assert '<drop 編號="28907" 怪物名稱="Lv50 Axeman Lucky Bag"' in drop.read_bytes().decode('utf-8')
