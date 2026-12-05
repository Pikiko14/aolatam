"""
Sincronizador del cliente local (C:\\AO\\Angels Online), parcheo de update26.pak,
modos estacionales (Normal, Navidad, Halloween, Sakura, Verano), consumible
custom de Rango (ID 83266, basado en sprite 8921 de 5873) y servidor local
de actualizacion para START.EXE (FTP + HTTP).

REGLA DE SEGURIDAD:
Antes de modificar cualquier archivo del cliente (update26.pak, START.EXE, reg.ini),
se crea siempre una copia de respaldo (.bak) intacta si no existe todavia.
"""
import asyncio
import html
import json
import logging
import os
import pathlib
import shutil
import sqlite3
import struct
import re
import subprocess
import time
import zlib

import configuracion as _cf

log = logging.getLogger('cliente_local')

RAIZ_PROYECTO = pathlib.Path(__file__).parent.parent

# LA ESTACION NO ESTA EN map041.mpc. Esta en stage.xml, en la escena 41:
#
#   normal     <場景 編號="41" ... 地圖檔="map\map041.mpc" ... 天氣="無" />
#   navidad    <場景 編號="41" ... 地圖檔="map\map041.mpc"
#                               裝飾地圖檔="map!xmas.mpc" ... 天氣="小雪" />
#
# O sea: un mapa de DECORACION aparte (裝飾地圖檔) que se pinta encima del
# mapa base, mas el clima. Comprobado en los veintitantos stage.xml de los
# paks: los que van sin nieve no traen 裝飾地圖檔 y llevan 天氣="0" o "無",
# y los dos de navidad (UPDATE17 y update26) traen 041xmas.mpc con
# 天氣="自動下雪" y "小雪".
#
# Antes esto cambiaba map041.mpc, que es el mapa BASE y no lleva estacion
# ninguna: por eso poner "normal" no quitaba la nieve. Y peor, para
# halloween/sakura/verano metia el mapa de decoracion en el sitio del base,
# que son archivos de la mitad de tamano.
#
# El pak que manda es update26.pak, el de numero mas alto que trae
# SETTING\ENG\STAGE.XML.
CONFIG_ESTACION = {
    'normal': {
        3:  (None, '無'),
        26: (None, '無'),
        29: (None, '無'),
        38: (None, '無'),
        41: (None, '無'),
        87: (None, '無'),
        88: (None, '無'),
    },
    'navidad': {
        3:  (r'map\003xmas.mpc', '自動下雪'),
        26: (r'map\026xmas.mpc', '小雪'),
        29: (r'map\029xmas.mpc', '小雪'),
        38: (r'map\038xmas.mpc', '小雪'),
        41: (r'map\041xmas.mpc', '小雪'),
        87: (r'map\087xmas.mpc', '自動下雪'),
        88: (r'map\088xmas.mpc', '自動下雪'),
    },
    'halloween': {
        3:  (r'map\003halloween.mpc', '無'),
        26: (r'map\026halloween.mpc', '無'),
        29: (r'map\029halloween.mpc', '無'),
        38: (r'map\038halloween.mpc', '無'),
        41: (r'map\041halloween.mpc', '無'),
        87: (None, '無'),
        88: (r'map\088halloween.mpc', '無'),
    },
    'sakura': {
        3:  (r'map\003sakura.mpc', '無'),
        26: (r'map\026sakura.mpc', '無'),
        29: (r'map\029sakura.mpc', '無'),
        38: (r'map\038sakura.mpc', '無'),
        41: (r'map\041sakura.mpc', '無'),
        87: (None, '無'),
        88: (None, '無'),
    },
    'verano': {
        3:  (None, '無'),
        26: (None, '無'),
        29: (None, '無'),
        38: (None, '無'),
        41: (r'map\041matsuri.mpc', '無'),
        87: (None, '無'),
        88: (None, '無'),
    },
}

ESTACIONES = {
    k: CONFIG_ESTACION[k][41] for k in CONFIG_ESTACION
}
MAPAS_ESTACION = CONFIG_ESTACION

TODOS_DECORADOS = {
    '003xmas.mpc', '003halloween.mpc', '003sakura.mpc',
    '026xmas.mpc', '026halloween.mpc', '026sakura.mpc',
    '029xmas.mpc', '029halloween.mpc', '029sakura.mpc',
    '038xmas.mpc', '038halloween.mpc', '038sakura.mpc',
    '041xmas.mpc', '041halloween.mpc', '041sakura.mpc', '041matsuri.mpc',
    '087xmas.mpc',
    '088xmas.mpc', '088halloween.mpc',
    'map041.mpc',
}

FUENTES_DECORADOS = {
    '003xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '003xmas.mpc',
    '026xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '026xmas.mpc',
    '029xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '029xmas.mpc',
    '038xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '038xmas.mpc',
    '041xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '041xmas.mpc',
    '087xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '087xmas.mpc',
    '088xmas.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '088xmas.mpc',
    '003halloween.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '003halloween.mpc',
    '026halloween.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '026halloween.mpc',
    '029halloween.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '029halloween.mpc',
    '038halloween.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '038halloween.mpc',
    '041halloween.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '041halloween.mpc',
    '088halloween.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE10' / 'map' / '088halloween.mpc',
    '003sakura.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE6' / 'map' / '003sakura.mpc',
    '026sakura.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE6' / 'map' / '026sakura.mpc',
    '029sakura.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE6' / 'map' / '029sakura.mpc',
    '038sakura.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE6' / 'map' / '038sakura.mpc',
    '041sakura.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE6' / 'map' / '041sakura.mpc',
    '041matsuri.mpc': RAIZ_PROYECTO / 'extracted_paks' / 'UPDATE19' / 'map' / '041matsuri.mpc',
}

DECORADOS_ESTACION = FUENTES_DECORADOS

MAX_CLIENTES = 10
RESPIRO_ENTRE_CLIENTES = 1.5


LINEA_XML_MEDALLA = (
    '    <\u9053\u5177 \u7de8\u865f="83266" \u539f\u578b\u4ecb\u9762="8921" '
    '\u57fa\u672c\u540d\u7a31="Rank Promotion Medal" \u7269\u54c1\u985e\u5225="\u7d93\u9a57\u5377" '
    '\u91cd\u91cf="1" \u50f9\u683c="100" \u6536\u8cfc\u50f9\u683c="10" '
    '\u52d5\u614b\u8cc7\u65991="3" \u52d5\u614b\u8cc7\u65992="1" log\u7b49\u7d1a="30" '
    '\u8aaa\u660e\u5b9a\u7fa9="Right click to use and automatically promote your character\'s Rank by +1 level." '
    '\u53ef\u5806\u758a="\u662f" \u53ef\u4f7f\u7528="\u662f" />'
)

# LA CAJA DE NIVEL 55 de los monstruos de Dark Cavern. Item propio (el cliente no trae caja de
# nivel 55): icono de la Lvl 50 Weapon Box (8756), \u7d05\u5305 como las cajas de equipo, y su
# \u52d5\u614b\u8cc7\u65991 = 89055 es la tabla de plantillas/drops_bolsas.json con lo que puede dar.
ITEM_CAJA_55 = 89055
CAJA_55_CONTENIDO = (
    (3041, "Crusader's Sword"), (3042, 'Rose Sword'), (3043, 'War Axe'), (3044, 'Fish Axe'),
    (3045, 'Silver-Edged Javelin'), (3046, 'Saw Spear'), (3047, 'Giant Bow'), (3048, 'Elf Wings'),
    (3049, 'Staff'), (3050, "Angel's Blessing"), (13511, 'Dark Lily Petal'),
    (1933, 'Sage Mantle'), (1934, 'Wings of Giant Dragon'),
    (1935, 'Necklace of High Clerist'), (1936, 'Necklace of Goddess'), (1937, 'Necklace of Devil'),
    (14704, 'SKY-Fish Bu55'), (14705, 'SKY-Fish Re55'),
)
_DESC_CAJA_55 = ('Open it to get one Lvl 55 item at random: weapon, mantle, necklace or robot. '
                 + ', '.join(n for _, n in CAJA_55_CONTENIDO) + '.')
LINEA_XML_CAJA_55 = (
    '    <\u9053\u5177 \u7de8\u865f="%d" \u539f\u578b\u4ecb\u9762="8756" '
    '\u57fa\u672c\u540d\u7a31="Lvl 55 Equipment Box" \u7269\u54c1\u985e\u5225="\u7d05\u5305" '
    '\u7269\u54c1\u7b49\u7d1a="55" \u91cd\u91cf="10" \u52d5\u614b\u8cc7\u65991="%d" log\u7b49\u7d1a="80" '
    '\u8aaa\u660e\u5b9a\u7fa9="%s" \u53ef\u4f7f\u7528="\u662f" />'
) % (ITEM_CAJA_55, ITEM_CAJA_55, _DESC_CAJA_55.replace('"', "'"))

# LAS MALETAS DE TRAJE AL AZAR del Item Mall: cada una da UNA maleta de set PD (la que al
# abrirse da el traje entero) de los 10 sets exoticos, al azar. Una de hombre y otra de mujer.
# Mismo truco que la caja de nivel 55: 紅包 con 動態資料1 = su propia tabla en drops_bolsas.json.
SETS_PD_AL_AZAR = (
    ('Dark Wizard / Dark Witch', 61598, 61599), ('Grand Imperial', 35671, 35672),
    ('Lucky Cat', 42129, 42130), ('Roman Officer', 57884, 57885), ('Fiery Onmyouji', 52424, 52425),
    ('Exion Military', 47699, 47700), ('Redheart', 54288, 54289), ('Xmas Bunny', 40069, 40070),
    ('Holy Priest / Priestess', 69732, 69733), ('Red Kimono', 72513, 72514),
)
ITEM_MALETA_PD_M, ITEM_MALETA_PD_F = 89056, 89057
MALETAS_PD = {
    ITEM_MALETA_PD_M: ('Random Exotic Costume Suitcase (M)', tuple(m for _, m, _f in SETS_PD_AL_AZAR)),
    ITEM_MALETA_PD_F: ('Random Exotic Costume Suitcase (F)', tuple(f for _, _m, f in SETS_PD_AL_AZAR)),
}
_DESC_MALETA_PD = ('Open it to get one complete exotic costume set at random: '
                   + ', '.join(t for t, _, _ in SETS_PD_AL_AZAR)
                   + '. It may also contain a Winter Holiday Suitcase Voucher.')


def _linea_xml_maleta_pd(iid):
    return ('    <道具 編號="%d" 原型介面="8967" '
            '基本名稱="%s" 物品類別="紅包" '
            '重量="10" 動態資料1="%d" log等級="80" '
            '說明定義="%s" 可使用="是" />'
            ) % (iid, MALETAS_PD[iid][0], iid, _DESC_MALETA_PD.replace('"', "'"))


# WINTER HOLIDAY PD NORMAL: el servidor no tiene PD Enchanted (pedido del usuario, 31/10/2026) y el cliente solo
# trae el Winter Holiday en version Enchanted (82662..82675, con ATK +3940 por pieza). Estas son copias SOLO
# ESTETICAS: mismo icono y apariencia, sin stats. El Exchange "Winter Holiday PD" (exchange.xml, grupo 622) las da
# en vez de las Enchanted. (id, gemelo Enchanted, icono, apariencia, nombre, columna de ranura, sexo)
PD_INVIERNO = (
    (89063, 82666, 50725, 5896, 'Winter Avidia Warm Fur Hat', '頭部裝備', '限男性'),
    (89064, 82667, 50726, 5897, 'Winter Avidia Sweater', '身體裝備', '限男性'),
    (89065, 82668, 50727, 5898, 'Winter Avidia Plush Gloves', '手部裝備', '限男性'),
    (89066, 82669, 50728, 5899, 'Winter Avidia Snow Boots', '腳部裝備', '限男性'),
    (89067, 82670, 50729, 5900, 'Winter Avidia Warm Fur Hat', '頭部裝備', '限女性'),
    (89068, 82671, 50730, 5901, 'Winter Avidia Sweater', '身體裝備', '限女性'),
    (89069, 82672, 50731, 5902, 'Winter Avidia Plush Gloves', '手部裝備', '限女性'),
    (89070, 82673, 50732, 5903, 'Winter Avidia Snow Boots', '腳部裝備', '限女性'),
    (89071, 82674, 50733, 5904, 'Winter Candy Pillow', None, None),
    (89072, 82675, 49220, 5259, 'Winter Alarm Clock', None, None),
)
# Las maletas (como las Enchanted 82662/82663): una pieza al azar de las seis de su sexo. 紅包 con su propia
# tabla en plantillas/drops_bolsas.json, como las maletas PD del Item Mall. (id, gemelo, nombre, piezas)
MALETAS_INVIERNO = (
    (89061, 82662, 'Winter Holiday Suitcase Box (M)', (89063, 89064, 89065, 89066, 89071, 89072)),
    (89062, 82663, 'Winter Holiday Suitcase Box (F)', (89067, 89068, 89069, 89070, 89071, 89072)),
)
# HUNTER PD NORMAL para el Angel Pass de pago (pase.py, 15/11/2026: "el premium dara tambien ese set pd para male y
# female su correlativo, pero sin ser enchanted"): copias SOLO ESTETICAS de Enchanted-Azure Hunter (hombre,
# 74748..74751) y Enchanted-Cherry Hunter (mujer, 74752..74755), como las de invierno. Mismo formato que PD_INVIERNO.
PD_HUNTER = (
    (89338, 74748, 49192, 5231, 'Azure Hunter Cowboy Hat', '頭部裝備', '限男性'),
    (89339, 74749, 49193, 5232, 'Azure Hunter Denim Jacket', '身體裝備', '限男性'),
    (89340, 74750, 49194, 5233, 'Azure Hunter Wrist Guard', '手部裝備', '限男性'),
    (89341, 74751, 49195, 5234, 'Azure Hunter Cowboy Boots', '腳部裝備', '限男性'),
    (89342, 74752, 49196, 5235, 'Cherry Hunter Cowboy Hat', '頭部裝備', '限女性'),
    (89343, 74753, 49197, 5236, 'Cherry Hunter Denim Jacket', '身體裝備', '限女性'),
    (89344, 74754, 49198, 5237, 'Cherry Hunter Wrist Guard', '手部裝備', '限女性'),
    (89345, 74755, 49199, 5238, 'Cherry Hunter Cowboy Boots', '腳部裝備', '限女性'),
)
# pieza de hombre -> la de mujer que le corresponde (el pase muestra la de hombre y a las mujeres les da esta)
HUNTER_MUJER = {PD_HUNTER[i][0]: PD_HUNTER[i + 4][0] for i in range(4)}
# Enchanted -> normal, para el exchange.xml.
GEMELOS_INVIERNO = {gem: iid for iid, gem, *_ in PD_INVIERNO}
GEMELOS_INVIERNO.update({gem: iid for iid, gem, _, _ in MALETAS_INVIERNO})


def _linea_xml_pd_invierno(pieza):
    iid, _, icono, apariencia, nombre, ranura, sexo = pieza
    if ranura:
        extra = '男女裝備="%s" %s="是" 說明定義="%s"' % (sexo, ranura, 'Male gear.' if sexo == '限男性' else 'Female gear.')
    else:                                                    # almohada y reloj: arma de disfraz de las dos manos
        extra = '動態資料1="50020" 右手裝備="是" 左手裝備="是"'
    return ('    <道具 編號="%d" 原型介面="%d" 原型外觀="%d" 基本名稱="%s" 物品類別="紙娃娃" %s '
            '綁定次數="1" log等級="80" 裝備綁定="是" />') % (iid, icono, apariencia, nombre, extra)


def _linea_xml_maleta_invierno(maleta):
    iid, _, nombre, piezas = maleta
    return ('    <道具 編號="%d" 原型介面="28836" 基本名稱="%s" 物品類別="紅包" 重量="10" 動態資料1="%d" log等級="80" '
            '說明定義="Open it to get one Winter Holiday PD item at random (appearance only, no stats)." 可使用="是" />'
            ) % (iid, nombre, iid)


# AURAS "LOW": versiones flojas de Might / Kyrio / Exu Angel's Aura (66374..66376), con el mismo icono de
# item y de buff. Cada una es un item propio de item9.xml y un hechizo propio de magic.xml (MAGIAS_PROPIAS),
# 3 horas como las originales. Grupo de buff (高權位) propio para no chocar con las fuertes.
# (item, icono del item, nombre, hechizo, icono del buff, grupo, columnas del hechizo, texto del buff, descripcion)
AURAS_LOW = (
    (89058, 35119, 'Low Attack Angel Aura', 23401, 10729, 1004,
     (('攻擊', 70), ('魔攻', 50), ('精準', 15)),
     'ATK+70, Spell ATK+50, and Accuracy+15', 'Gives Melee ATK +70, Spell ATK +50, and Accuracy +15.'),
    (89059, 39241, 'Low Defense Angel Aura', 23402, 10730, 1005,
     (('防禦', 90), ('魔防', 60), ('靈敏', 15)),
     'DEF+90, Spell DEF+60, and Agility+15', 'Gives Melee DEF +90, Spell DEF +60, and Agility +15.'),
    (89060, 36987, 'Low Exu Angel Aura', 23403, 31174, 1006,
     (('HP', 200), ('HP定義', '最大值'), ('MP', 150), ('MP定義', '最大值'), ('移動速度', 5), ('負重', 2000)),
     'HP+200, MP+150, Load+2,000, and Movement Speed+5%',
     'Gives HP +200, MP +150, Load +2000, and Movement Speed +5%.'),
)


def _linea_xml_aura(aura):
    iid, icono, nombre, mid, _, _, _, _, desc = aura
    return ('    <道具 編號="%d" 原型介面="%d" 基本名稱="%s" 物品類別="一般" 常駐法術="%d" 重量="1" '
            'log等級="70" 說明定義="Right-click to use. %s" 不可交易="是" 可使用="是" 不可存倉庫="是" />'
            ) % (iid, icono, nombre, mid, desc)


# Los hechizos de las auras, como filas de magic.xml: {id: {columna: valor}}. El servidor los suma a los
# de magic.xml (combate._magic_xml) y _parchear_magias_propias_xml_bytes los mete en el del cliente.
MAGIAS_PROPIAS = {
    mid: dict([('編號', str(mid)), ('介面圖號', str(icono_buff)), ('名稱', nombre), ('對象', '自己')]
              + [(k, str(v)) for k, v in cols]
              + [('高權位', str(grupo)), ('低權位', '1'), ('後置時間', '500'), ('持續時間', '10800'), ('公式', '2'),
                 ('說明', 'Grants %s for %%1.' % texto), ('死亡不消失', '是'), ('同類無法使用', '是')])
    for _, _, nombre, mid, icono_buff, grupo, cols, texto, _ in AURAS_LOW
}


# El icono de la carga de Trade Routes (trade_routes.MAGIA_CARGA): solo para enseñar el tiempo que queda.
MAGIAS_PROPIAS[23410] = {'編號': '23410', '介面圖號': '10827', '名稱': 'Carrying Cargo', '對象': '自己',
                         '高權位': '23410', '低權位': '1', '後置時間': '500', '持續時間': '1800', '公式': '2',
                         '說明': 'You carry Trade Routes cargo. Deliver it before the time runs out (%1).',
                         '同類無法使用': '是'}

# Los iconos del clima, de la tierra salvaje y de la agitada (mundo_vivo.py, 23420..23428).
try:
    from mundo_vivo import magias_propias as _mv_magias
    MAGIAS_PROPIAS.update(_mv_magias())
except Exception:
    pass
try:                                    # los iconos de las bendiciones de la Torre de Babel (torre_roguelike.py)
    from torre_roguelike import magias_propias as _tr_magias
    MAGIAS_PROPIAS.update(_tr_magias())
except Exception:
    pass
try:                                    # el icono de la temporada hardcore (hardcore.py)
    from hardcore import magias_propias as _hc_magias
    MAGIAS_PROPIAS.update(_hc_magias())
except Exception:
    pass


def _parchear_cast_rapido_xml_bytes(xml_bytes: bytes) -> bytes:
    """前置時間 de los AOE de mago de combate.CAST_RAPIDO, para que la barra de lanzamiento del cliente dure lo mismo."""
    import combate
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = [False]

    def _fila(m):
        tag = m.group(0)
        id_m = re.search(r'編號="(\d+)"', tag)
        if not id_m or int(id_m.group(1)) not in combate.CAST_RAPIDO:
            return tag
        nuevo = re.sub(r'前置時間="\d+"', '前置時間="%d"' % combate.CAST_RAPIDO_MS, tag)
        cambio[0] = cambio[0] or nuevo != tag
        return nuevo
    txt = re.sub(r'<法術\s[^>]*?/>', _fila, txt)
    return txt.encode('utf-8') if cambio[0] else xml_bytes


def _parchear_sp_barato_xml_bytes(xml_bytes: bytes) -> bytes:
    """消耗SP燈 de los poderes de combate.sp_de_fila (1 lampara hasta habilidad de nivel 60), para el texto del cliente."""
    import combate
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = [False]

    def _fila(m):
        tag = m.group(0)
        sp_m = re.search(r'消耗SP燈="(\d+)"', tag)
        if not sp_m:
            return tag
        fila = dict(re.findall(r'(\S+?)="([^"]*)"', tag))
        nuevo_sp = combate.sp_de_fila(fila, int(sp_m.group(1)))
        if nuevo_sp == int(sp_m.group(1)):
            return tag
        cambio[0] = True
        return tag.replace(sp_m.group(0), '消耗SP燈="%d"' % nuevo_sp)
    txt = re.sub(r'<法術\s[^>]*?/>', _fila, txt)
    return txt.encode('utf-8') if cambio[0] else xml_bytes


def _parchear_aoe_arma_xml_bytes(xml_bytes: bytes) -> bytes:
    """Los AOE de arma con mana y 2 s de enfriamiento (combate.ajustes_de_fila), para el texto y el coste del cliente."""
    import combate
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = [False]

    def _fila(m):
        tag = m.group(0)
        id_m = re.search(r'編號="(\d+)"', tag)
        if not id_m or int(id_m.group(1)) not in combate.AOE_ARMA:
            return tag
        aj = combate.ajustes_de_fila(int(id_m.group(1)), dict(re.findall(r'(\S+?)="([^"]*)"', tag)))
        if not aj:
            return tag
        nuevo = tag
        mp = '消耗MP="%s"' % aj['消耗MP']
        if '消耗MP="' in nuevo:
            nuevo = re.sub(r'消耗MP="\d*"', mp, nuevo)
            nuevo = re.sub(r'\s消耗SP燈="\d*"', '', nuevo)
        elif '消耗SP燈="' in nuevo:
            nuevo = re.sub(r'消耗SP燈="\d*"', mp, nuevo)          # el mana, donde iba el SP
        else:
            nuevo = nuevo.replace(' 前置時間=', ' %s 前置時間=' % mp, 1)
        # el enfriamiento del servidor (el de Axe es 2,1 s), no el recalculado sobre un xml ya parcheado
        cd = int(combate.datos_magia(int(id_m.group(1))).get('cd_ms') or 0) or int(aj['後置時間'])
        nuevo = re.sub(r'後置時間="\d*"', '後置時間="%d"' % cd, nuevo)
        # una 高權位 propia, para que su enfriamiento no pare a los demas poderes: ver combate.AOE_ARMA_CLASE_CLIENTE
        nuevo = re.sub(r'高權位="\d*"', '高權位="%d"' % combate.AOE_ARMA_CLASE_CLIENTE, nuevo)
        cambio[0] = cambio[0] or nuevo != tag
        return nuevo
    txt = re.sub(r'<法術\s[^>]*?/>', _fila, txt)
    return txt.encode('utf-8') if cambio[0] else xml_bytes


def _parchear_cartas_hora_xml_bytes(xml_bytes: bytes) -> bytes:
    """到期時間型="是" en las cartas (combate.es_fila_de_carta): asi el cliente cuenta atras su tiempo (03/12/2026)."""
    import combate
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = [False]

    def _fila(m):
        tag = m.group(0)
        if '到期時間型=' in tag:
            return tag
        fila = dict(re.findall(r'(\S+?)="([^"]*)"', tag))
        if not combate.es_fila_de_carta(fila):
            return tag
        cambio[0] = True
        return tag[:-2].rstrip() + ' 到期時間型="是" />'
    txt = re.sub(r'<法術\s[^>]*?/>', _fila, txt)
    return txt.encode('utf-8') if cambio[0] else xml_bytes


def _parchear_msg_propios_xml_bytes(xml_bytes: bytes, textos=None) -> bytes:
    """Los textos propios de msg.xml (trade_routes.TEXTOS: el Guild Clerk). Anade los que falten y corrige los que
    cambiaron."""
    if textos is None:
        import trade_routes
        textos = trade_routes.TEXTOS
    txt = xml_bytes.decode('utf-8', errors='ignore')
    nuevas = []
    for mid, texto in sorted(textos.items()):
        fila = '<字串 編號="%d" 文字="%s" />' % (mid, html.escape(texto, quote=True))
        vieja = re.search(r'<字串 編號="%d" [^>]*/>' % mid, txt)
        if vieja:
            if vieja.group(0) != fila:
                txt = txt[:vieja.start()] + fila + txt[vieja.end():]
        else:
            nuevas.append('    ' + fila + chr(13) + chr(10))
    if nuevas:
        txt = txt.replace('</root>', ''.join(nuevas) + '</root>', 1)
    out = txt.encode('utf-8')
    return out if out != xml_bytes.decode('utf-8', errors='ignore').encode('utf-8') else xml_bytes


def _parchear_magias_propias_xml_bytes(xml_bytes: bytes) -> bytes:
    """Anade a magic.xml las filas de MAGIAS_PROPIAS que falten."""
    txt = xml_bytes.decode('utf-8', errors='ignore')
    nuevas = ''.join(chr(9) + '<法術 %s />' % ' '.join('%s="%s"' % kv for kv in fila.items()) + chr(13) + chr(10)
                     for mid, fila in MAGIAS_PROPIAS.items() if '編號="%d"' % mid not in txt)
    if not nuevas:
        return xml_bytes
    return txt.replace('</root>', nuevas + '</root>', 1).encode('utf-8')


# Filas propias que van en item9.xml: (id, linea).
# MOUNT COIN: la moneda de las monturas raras (Event Overview > Exchange > Ride and Robots). La sueltan los
# monstruos de Dark Cavern y su jefe (instancia_oscura.botin_instancia). Icono de la Dailies Gold Coin (22252).
ITEM_MONEDA_MONTURA = 89073
_DESC_MONEDA_MONTURA = ('Dropped in the Dark Cavern instance. Exchange it in Event Overview > Exchange > Ride and Robots '
                        'for rare Lv50-60 mounts.')
LINEA_XML_MONEDA_MONTURA = (
    '    <道具 編號="%d" 原型介面="30691" 基本名稱="Mount Coin" 物品類別="一般" 重量="1" log等級="60" '
    '說明定義="%s" 可堆疊="是" />') % (ITEM_MONEDA_MONTURA, _DESC_MONEDA_MONTURA)

# HONOR POINT (26/11/2026): la moneda del PvP (server/honor.py), para la tienda de fashion PD de Event Overview >
# Exchange > Honor (tools/tienda_honor.py). Icono de Nary's Honoraria (6506).
ITEM_HONOR = 89350
_DESC_HONOR = ('Won in PvP: duels, Hunted Hunter, Angel Arena, Holy Battlefield, League War, MOBA and player kills. '
               'Exchange it in Event Overview > Exchange > Honor for fashion, wings and mounts.')
LINEA_XML_HONOR = (
    '    <道具 編號="%d" 原型介面="9515" 基本名稱="Honor Point" 物品類別="一般" 重量="0" log等級="1" '
    '說明定義="%s" 可堆疊="是" />') % (ITEM_HONOR, _DESC_HONOR)

# LAS LUCKY BAGS DEL ITEM MALL por clase (Lv30-60), montura y craftsman (03/11/2026): items propios de item9.xml como
# la caja de nivel 55, con su contenido en plantillas/lucky_bags_mall.json (tools/generar_lucky_bags.py), que tambien
# lo pone en drops_bolsas.json con el mismo id para abrirlas.
def _lucky_bags_mall():
    try:
        return json.loads((pathlib.Path(__file__).parent / 'plantillas' / 'lucky_bags_mall.json')
                          .read_text(encoding='utf-8'))
    except Exception:
        return []


LUCKY_BAGS_MALL = _lucky_bags_mall()
ICONO_LUCKY_BAG = 8747                  # el de las Lv70 <Clase> Lucky Bag


def _linea_xml_lucky_bag(bolsa):
    return ('    <道具 編號="%d" 原型介面="%d" 基本名稱="%s" 物品類別="紅包" 物品等級="%d" 重量="10" '
            '動態資料1="%d" log等級="80" 說明定義="%s" 可使用="是" />'
            ) % (bolsa['id'], bolsa.get('icono', ICONO_LUCKY_BAG), bolsa['nombre'], bolsa['nivel'], bolsa.get('tabla', bolsa['id']),
                 bolsa['descripcion'].replace('"', "'"))


# EL SET DE RECOLECTOR (plantillas/set_recolector.json, tools/generar_lucky_bags.py): 12 piezas propias con carga.
def _set_recolector():
    try:
        return json.loads((pathlib.Path(__file__).parent / 'plantillas' / 'set_recolector.json')
                          .read_text(encoding='utf-8'))
    except Exception:
        return []


SET_RECOLECTOR = _set_recolector()


# TRADE ROUTES (trade_routes.py): las tres cargas, intransferibles. Solo se llevan; se entregan en el Guild Clerk.
def _linea_xml_carga(c):
    desc = ('Trade Routes cargo. Deliver it at the Guild Clerk of its destination city before time runs out. '
            'It cannot be traded, sold, dropped or stored.')
    return ('    <道具 編號="%d" 原型介面="%d" 基本名稱="%s" 物品類別="一般" 重量="1" log等級="60" 說明定義="%s" '
            '不可交易="是" />') % (c['item'], c['icono'], c['nombre'], desc)


def _cargas_trade_routes():
    import trade_routes
    return [trade_routes.CARGAS[k] for k in sorted(trade_routes.CARGAS)]
_IDS_LUCKY_BAGS = {b['id'] for b in LUCKY_BAGS_MALL} | {p['id'] for p in SET_RECOLECTOR}
LINEAS_ITEM9_PROPIAS = ((83266, LINEA_XML_MEDALLA), (ITEM_CAJA_55, LINEA_XML_CAJA_55),
                        (ITEM_MONEDA_MONTURA, LINEA_XML_MONEDA_MONTURA), (ITEM_HONOR, LINEA_XML_HONOR)) + tuple(
    (c['item'], _linea_xml_carga(c)) for c in _cargas_trade_routes()) + tuple(
    (iid, _linea_xml_maleta_pd(iid)) for iid in MALETAS_PD) + tuple(
    (aura[0], _linea_xml_aura(aura)) for aura in AURAS_LOW) + tuple(
    (pieza[0], _linea_xml_pd_invierno(pieza)) for pieza in PD_INVIERNO) + tuple(
    (pieza[0], _linea_xml_pd_invierno(pieza)) for pieza in PD_HUNTER) + tuple(
    (maleta[0], _linea_xml_maleta_invierno(maleta)) for maleta in MALETAS_INVIERNO) + tuple(
    (bolsa['id'], _linea_xml_lucky_bag(bolsa)) for bolsa in LUCKY_BAGS_MALL) + tuple(
    (pieza['id'], pieza['linea']) for pieza in SET_RECOLECTOR)


# DONDE ESTA EL CLIENTE.
#
# Estaba escrito a mano en cinco sitios como C:\AO\Angels Online, asi que
# a quien lo tuviera en otro lado no le funcionaba nada de la parte del
# cliente y encima sin decir por que. Ahora se busca.
#
# Un directorio es el cliente si tiene Angel.exe y al menos un .pak. Se
# mira, en este orden: lo que diga la variable de entorno AO_CLIENTE, lo
# que diga RUTA_CLIENTE en configuracion.py, los sitios de siempre, y los
# vecinos del propio repo (que es lo habitual: el cliente al lado del
# servidor). Si no aparece ninguno se devuelve igual la ruta configurada,
# y quien la use ya comprueba que exista.
_CLIENTE_CACHE = None


def _unidades() -> list:
    """Las letras de unidad montadas, de la C en adelante.

    Se saltan las que no responden: una unidad de red caida o un lector
    vacio cuelgan el arranque si se les pregunta sin mas.
    """
    if os.name != 'nt':
        return []
    salida = []
    for letra in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
        try:
            if pathlib.Path('%s:' % letra + os.sep).is_dir():
                salida.append(letra)
        except OSError:
            continue
    return salida


def _parece_cliente(d: pathlib.Path) -> bool:
    try:
        if not ((d / 'angel.dat').exists() or (d / 'Angel.exe').exists()):
            return False
        return any(d.glob('*.pak')) or any(d.glob('*.PAK'))
    except OSError:
        return False


def _candidatos_cliente():
    """Rutas donde puede estar el cliente, de la mas probable a la menos.

    Es un GENERADOR a proposito: lo caro es recorrer las unidades, y con
    la ruta configurada bien puesta no hace falta llegar ahi. Devolviendo
    una lista entera, el arranque se iba a dos segudos y medio aunque el
    cliente estuviera en el primer sitio que se mira.
    """
    env = os.environ.get('AO_CLIENTE')
    if env:
        yield pathlib.Path(env)
    configurada = str(getattr(_cf, 'RUTA_CLIENTE', '') or '')
    if configurada:
        yield pathlib.Path(configurada)

    # Vecinos del repo: lo normal es el cliente al lado del servidor.
    base = RAIZ_PROYECTO
    for arriba in (base, base.parent, base.parent.parent):
        try:
            if not arriba.is_dir():
                continue
            for hijo in sorted(arriba.iterdir()):
                if hijo.is_dir() and 'angel' in hijo.name.lower():
                    yield hijo
                    for nieto in ('Angels Online', 'client', 'cliente'):
                        yield hijo / nieto
        except OSError:
            continue

    # Y por ultimo las unidades, a lo ancho. El cliente puede estar en
    # C:\AO\Angels Online, en C:\Angels Online a secas, en D:, E:, F:, G:
    # o colgado de cualquier carpeta intermedia (D:\Juegos\MMO\Angels
    # Online). Por eso se recorre por PROFUNDIDAD en vez de adivinar
    # nombres: tres niveles desde la raiz de cada unidad.
    #
    # Lo que lo mantiene rapido es la lista de carpetas que NO se pisan:
    # Windows y compania tienen decenas de miles de subdirectorios y ahi
    # no va a estar el juego.
    limite = time.monotonic() + SEGUNDOS_BUSQUEDA
    raices = [pathlib.Path('%s:' % l + os.sep) for l in _unidades()]
    for d in _por_niveles(raices, PROF_BUSQUEDA, limite):
        yield d
    if time.monotonic() > limite:
        log.info('busqueda del cliente cortada a los %.0f s'
                 % SEGUNDOS_BUSQUEDA)


# Carpetas que no se recorren buscando el cliente: son enormes y el juego
# no va a estar ahi.
SALTAR = {
    'windows', '$recycle.bin', 'system volume information', 'programdata',
    'appdata', 'perflogs', 'recovery', 'msocache', 'node_modules',
    '.git', 'onedrive', 'temp', 'tmp', 'cache', '$winreagent',
}

# Cuantos niveles por debajo de la raiz de cada unidad, y cuantos segundos
# como mucho. Sin el tope de tiempo, con el cliente en ningun lado, tres
# niveles de cinco unidades tardaban 42 segundos y el servidor se quedaba
# parado al arrancar. Los casos normales ni se enteran: con la ruta
# configurada se resuelve en 0,00 s y no se llega nunca a esta parte.
PROF_BUSQUEDA = 3
SEGUNDOS_BUSQUEDA = 3.0
# Los dos primeros niveles van SIN tope de tiempo. Son unos 900 directorios
# en total y cubren lo que de verdad pasa -- C:\Angels Online, C:\AO\Angels
# Online, D:\Games\Angels Online -- asi que vale la pena asegurarlos aunque
# el disco este frio. El tercero es un extra y se corta si tarda.
PROF_SIN_TOPE = 2


def _por_niveles(raices, prof: int, limite: float = None):
    """Los directorios colgados de esas raices, nivel a nivel.

    Va a lo ANCHO y mezclando TODAS las unidades: primero el nivel 1 de
    C:, D:, E:..., luego el nivel 2 de todas, y asi. Es lo que hace que
    valga la pena: recorriendo una unidad entera antes de pasar a la
    siguiente, el tiempo se acababa dentro de C: y un cliente en F: no
    aparecia nunca, aunque estuviera a dos carpetas de la raiz.
    """
    nivel = list(raices)
    for hondura in range(prof):
        siguiente = []
        # Los primeros niveles no se cortan: ver PROF_SIN_TOPE.
        tope = None if hondura < PROF_SIN_TOPE else limite
        for d in nivel:
            if tope is not None and time.monotonic() > tope:
                return
            try:
                hijos = sorted(d.iterdir())
            except OSError:
                continue
            for h in hijos:
                try:
                    if not h.is_dir() or h.name.lower() in SALTAR:
                        continue
                except OSError:
                    continue
                yield h
                siguiente.append(h)
        nivel = siguiente


def ruta_cliente(refrescar: bool = False) -> pathlib.Path:
    """El directorio del cliente, buscandolo si hace falta."""
    global _CLIENTE_CACHE
    if _CLIENTE_CACHE is not None and not refrescar:
        return _CLIENTE_CACHE

    configurada = str(getattr(_cf, 'RUTA_CLIENTE', '') or '')
    vistos = set()
    for c in _candidatos_cliente():
        k = str(c).lower()
        if k in vistos:
            continue
        vistos.add(k)
        if _parece_cliente(c):
            if configurada and k != configurada.lower():
                log.info('cliente encontrado en %s (RUTA_CLIENTE decia %s)'
                         % (c, configurada))
            _CLIENTE_CACHE = c
            return c

    log.info('no se encontro el cliente; la parte del cliente se queda sin hacer')
    _CLIENTE_CACHE = pathlib.Path(configurada) if configurada else pathlib.Path('.')
    return _CLIENTE_CACHE


def _asegurar_bak(ruta: pathlib.Path) -> pathlib.Path:
    """Crea una copia .bak del archivo original si aun no existe."""
    bak = ruta.with_name(ruta.name + '.bak')
    if ruta.exists() and not bak.exists():
        shutil.copy2(ruta, bak)
        log.info(f"Backup creado: {bak}")
    return bak


def _monturas_reemplazadas() -> dict:
    """{item: {atributo: valor}} de server/plantillas/monturas_reemplazadas.json (tools/montura_abismo.py): monturas
    del juego con otro aspecto y otros datos (el Celestial Draco con el leon celestial, 13/11/2026)."""
    try:
        return json.loads((pathlib.Path(__file__).parent / 'plantillas' / 'monturas_reemplazadas.json')
                          .read_text(encoding='utf-8'))
    except Exception:
        return {}


def _parchear_monturas_reemplazadas_xml_bytes(xml_bytes: bytes) -> bytes:
    """Reescribe en un item*.xml los atributos de las monturas de _monturas_reemplazadas."""
    datos = _monturas_reemplazadas()
    if not datos:
        return xml_bytes
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = False
    for iid, attrs in datos.items():
        m = re.search(r'<道具 編號="%s"[^>]*/>' % iid, txt)
        if not m:
            continue
        fila = m.group(0)
        for k, v in attrs.items():
            if v is None:                       # quitar ese atributo (los bonos del original)
                fila = re.sub(r'\s%s="[^"]*"' % re.escape(k), '', fila, count=1)
                continue
            v = str(v).replace('"', "'")
            if re.search(r'\s%s="[^"]*"' % re.escape(k), fila):
                fila = re.sub(r'(\s%s=)"[^"]*"' % re.escape(k), lambda mm: '%s"%s"' % (mm.group(1), v), fila, count=1)
            else:
                fila = fila[:-2].rstrip() + ' %s="%s" />' % (k, v)
        if fila != m.group(0):
            txt = txt[:m.start()] + fila + txt[m.end():]
            cambio = True
    return txt.encode('utf-8') if cambio else xml_bytes


def _parchear_item9_xml_bytes(xml_bytes: bytes) -> bytes:
    """Inserta en item9.xml los items propios que falten (83266 Rank Promotion Medal y la
    caja de nivel 55 de Dark Cavern)."""
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = False
    for iid, linea in LINEAS_ITEM9_PROPIAS:
        if '\u7de8\u865f="%d"' % iid in txt:
            # Las Lucky Bag del Mall se regeneran (tools/generar_lucky_bags.py): su fila se reescribe si cambio.
            if iid in _IDS_LUCKY_BAGS:
                vieja = re.search(r'[ \t]*<\u9053\u5177 \u7de8\u865f="%d"[^>]*/>' % iid, txt)
                if vieja and vieja.group(0) != linea:
                    txt = txt.replace(vieja.group(0), linea, 1)
                    cambio = True
            continue
        objetivo = '    <\u9053\u5177 />'
        if objetivo in txt:
            txt = txt.replace(objetivo, linea, 1)
        else:
            txt = txt.replace('</root>', linea + '\r\n' + '</root>', 1)
        cambio = True
    return txt.encode('utf-8') if cambio else xml_bytes


_MARCAS_EQUIPO_XML = (
    '右手裝備=', '左手裝備=', '頭部裝備=', '身體裝備=',
    '身體袍=', '手部裝備=', '腳部裝備=', '飾品裝備=',
    '背部裝備=', '頭部面罩=',
)


def _parchear_equipo_ligado_vendible_xml_bytes(xml_bytes: bytes) -> bytes:
    """Da precio de venta NPC al equipo ligado que carece de el.

    Los premios S/Fine (por ejemplo Silent Scream 48357) traen
    ``不可交易`` para impedir comercio entre jugadores y un precio de lista,
    pero no ``收購價格``. El cliente por ello no los admite en la cesta del
    vendedor. Se conserva la prohibicion de comerciarlos y solo se agrega el
    valor de recompra, igual a la mitad del precio de lista que ya aplica el
    servidor.
    """
    txt = xml_bytes.decode('utf-8', errors='ignore')

    def _parchear(m):
        tag = m.group(0)
        if ('不可交易="是"' not in tag or '收購價格=' in tag
                or not any(marca in tag for marca in _MARCAS_EQUIPO_XML)):
            return tag
        precio_m = re.search(r'價格="(\d+)"', tag)
        if not precio_m:
            return tag
        precio_venta = max(1, int(precio_m.group(1)) // 2)
        return tag[:-2].rstrip() + f' 收購價格="{precio_venta}" />'

    txt = re.sub(r'<道具\b[^>]*?/>', _parchear, txt)
    return txt.encode('utf-8')


def _parchear_venta_por_nivel_xml_bytes(xml_bytes: bytes) -> bytes:
    """El 收購價格 (lo que el cliente enseña que paga la tienda) de lo que se vende a precio fijo (venta_nivel.fijo: todo
    lo que no se compra en tiendas ni en el Item Mall, 100 de oro desde el 21/11/2026). Sin el, la tienda seguia
    enseñando el precio viejo aunque el servidor pagara el nuevo ("no funciona lo de vender gear...", 05/11/2026).

    Solo toca lo que el cliente ya deja vender (lo que trae 收購價格) y el equipo de nivel 1..60 sin el, que se vende
    desde el 05/11/2026 (venta_nivel.precio); lo demas (objetos de mision, etc.) sigue sin poder venderse."""
    import venta_nivel
    txt = xml_bytes.decode('utf-8', errors='ignore')
    cambio = [False]
    nuevo = venta_nivel.PRECIO_FIJO

    def _parchear(m):
        tag = m.group(0)
        id_m = re.search(r'編號="(\d+)"', tag)
        if not id_m or not venta_nivel.fijo(int(id_m.group(1))):
            return tag
        actual = re.search(r'收購價格="(\d+)"', tag)
        if actual:
            if int(actual.group(1)) == nuevo:
                return tag
            cambio[0] = True
            return tag[:actual.start(1)] + str(nuevo) + tag[actual.end(1):]
        if venta_nivel.precio(int(id_m.group(1))) <= 0:
            return tag
        cambio[0] = True
        return tag[:-2].rstrip() + f' 收購價格="{nuevo}" />'

    txt = re.sub(r'<道具\b[^>]*?/>', _parchear, txt)
    return txt.encode('utf-8') if cambio[0] else xml_bytes


def apilables_del_mall() -> set:
    """Los objetos que el Item Mall vende con cantidad > 1 y el servidor ya
    apila (inventario.es_apilable). Si el cliente no los tiene como 可堆疊,
    cuenta una casilla por unidad y la Store Cabinet dice "There is not enough
    space in the bag" aunque el servidor los meta en un solo monton."""
    import inventario
    try:
        filas = json.loads((pathlib.Path(__file__).parent / 'plantillas' / 'item_mall.json')
                           .read_text(encoding='utf-8')).get('rows') or []
    except Exception:
        return set()
    return {int(f['item']) for f in filas
            if int(f.get('quantity') or 1) > 1 and inventario.es_apilable(int(f['item']))}


def _parchear_apilables_xml_bytes(xml_bytes: bytes, ids=None) -> bytes:
    """Pone 可堆疊="是" a esos objetos."""
    ids = apilables_del_mall() if ids is None else set(ids)
    if not ids:
        return xml_bytes
    txt = xml_bytes.decode('utf-8', errors='ignore')

    def _parchear(m):
        tag = m.group(0)
        ident = re.match(r'<道具\s+編號="(\d+)"', tag)
        if not ident or int(ident.group(1)) not in ids:
            return tag
        if re.search(r'\s可堆疊="', tag):
            return re.sub(r'(\s)可堆疊="[^"]*"', r'\g<1>可堆疊="是"', tag, count=1)
        return tag[:-2].rstrip() + ' 可堆疊="是" />'

    return re.sub(r'<道具\b[^>]*?/>', _parchear, txt).encode('utf-8')


def _parchear_descripciones_xml_bytes(xml_bytes: bytes, etiqueta: str = '道具',
                                      campo: str = '說明定義',
                                      config: str = 'DESCRIPCIONES_ITEMS') -> bytes:
    """Pone la descripcion de las filas de configuracion.<config>: el
    說明定義 de los objetos o el 說明 de las magias (el texto del icono del buff)."""
    cambios = {int(k): str(v) for k, v in (getattr(_cf, config, None) or {}).items()}
    if config == 'DESCRIPCIONES_ITEMS':
        # Las de los objetos propios que ya estaban en el cliente (item9 solo anade los que faltan): las maletas PD
        # dicen ahora que pueden traer el Suitcase Voucher.
        for iid in MALETAS_PD:
            cambios.setdefault(iid, _DESC_MALETA_PD)
    if not cambios:
        return xml_bytes
    txt = xml_bytes.decode('utf-8', errors='ignore')

    def _parchear(m):
        tag = m.group(0)
        ident = re.match(r'<%s\s+編號="(\d+)"' % etiqueta, tag)
        if not ident or int(ident.group(1)) not in cambios:
            return tag
        nuevo = html.escape(cambios[int(ident.group(1))], quote=True)
        if re.search(r'\s%s="' % campo, tag):
            return re.sub(r'(\s)%s="[^"]*"' % campo, lambda _m: f'{_m.group(1)}{campo}="{nuevo}"', tag, count=1)
        return tag[:-2].rstrip() + f' {campo}="{nuevo}" />'

    return re.sub(r'<%s\b[^>]*?/>' % etiqueta, _parchear, txt).encode('utf-8')


def _parchear_battlepass_xml_bytes(xml_bytes: bytes) -> bytes:
    """Alarga la temporada pase.TEMPORADA del Angel Pass.

    El cliente elige la temporada con el reloj del PC entre las filas de su
    battlepass.xml (FUN_006f6d50) y las tres del pak acababan en 2025: la
    ventana salia "Null". Pactado con el usuario el 21/10/2026.
    """
    import pase
    txt = xml_bytes.decode('utf-8', errors='ignore')

    def _fila(m):
        tag = m.group(0)
        for campo, valor in (('開始時間', pase.INICIO_TEMPORADA), ('結束時間', pase.FIN_TEMPORADA),
                             ('任務結束時間', pase.FIN_TEMPORADA)):
            tag = re.sub(r'(\s%s=")\d+(")' % campo, r'\g<1>%s\g<2>' % valor, tag)
        return tag

    txt = re.sub(r'<battlepass 編號="%d"[^>]*/>' % pase.TEMPORADA, _fila, txt)
    return txt.encode('utf-8')


URL_NOTICIAS = 'http://127.0.0.1:%d/news.htm?p=%s'


def url_noticias(puerto, pagina):
    """La URL de una pagina de noticias: en el host que se le da al launcher (PARCHE_HOST; 127.0.0.1 en local)."""
    host = getattr(_cf, 'PARCHE_HOST', '127.0.0.1') or '127.0.0.1'
    return 'http://%s:%d/news.htm?p=%s' % (host, puerto, pagina)


BOTONES_NOTICIAS = (('Server News', 'news'), ('Events', 'events'),
                    ('Server Info', 'info'), ('Game News', 'notes'))


def _parchear_activityurl_xml_bytes(xml_bytes: bytes) -> bytes:
    """Event News: los botones de activityurl.xml abren la pagina local
    (/news.htm del HTTP del launcher) en vez de igg.com. Pactado con el
    usuario el 21/10/2026."""
    txt = xml_bytes.decode('utf-8', errors='ignore')
    puerto = int(getattr(_cf, 'PUERTO_UPDATE_HTTP', 8280))
    for i, (titulo, pagina) in enumerate(BOTONES_NOTICIAS, 1):
        def _fila(m, titulo=titulo, pagina=pagina):
            tag = re.sub(r'名稱="[^"]*"', '名稱="%s"' % titulo, m.group(0))
            return re.sub(r'網址="[^"]*"', '網址="%s"' % url_noticias(puerto, pagina), tag)
        txt = re.sub(r'<活動資訊 編號="%d"[^>]*/>' % i, _fila, txt)
    return txt.encode('utf-8')


def registrar_medalla_en_servidor():
    """Asegura que el item 83266 exista en content.db, extracted_paks y client_tables.json."""
    # 1. extracted_paks/update26/setting/eng/item9.xml
    f_xml = RAIZ_PROYECTO / 'extracted_paks' / 'update26' / 'setting' / 'eng' / 'item9.xml'
    if f_xml.exists():
        try:
            orig = f_xml.read_bytes()
            nuevo = _parchear_item9_xml_bytes(orig)
            if nuevo != orig:
                f_xml.write_bytes(nuevo)
        except Exception as e:
            log.warning(f"No se pudo actualizar {f_xml}: {e}")

    # 2. corpus/content.db (tabla item9)
    db_path = RAIZ_PROYECTO / 'corpus' / 'content.db'
    if db_path.exists():
        try:
            con = sqlite3.connect(db_path)
            cur = con.execute('SELECT id FROM item9 WHERE id = ?', ('83266',)).fetchone()
            if not cur:
                con.execute(
                    'INSERT INTO item9 (id, "\u539f\u578b\u4ecb\u9762", "\u57fa\u672c\u540d\u7a31", '
                    '"\u7269\u54c1\u985e\u5225", weight, price, "\u6536\u8cfc\u50f9\u683c", '
                    '"\u52d5\u614b\u8cc7\u65991", "\u52d5\u614b\u8cc7\u65992", "log\u7b49\u7d1a", '
                    '"\u8aaa\u660e\u5b9a\u7fa9", "\u53ef\u5806\u758a", "\u53ef\u4f7f\u7528", _pak) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (
                        '83266', '8921', 'Rank Promotion Medal', '\u7d93\u9a57\u5377',
                        '1', '100', '10', '3', '1', '30',
                        "Right click to use and automatically promote your character's Rank by +1 level.",
                        '\u662f', '\u662f', 'update26'
                    )
                )
                con.commit()
                log.info("Item 83266 (Rank Promotion Medal) registrado en corpus/content.db")
            if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(ITEM_CAJA_55),)).fetchone():
                con.execute(
                    'INSERT INTO item9 (id, "原型介面", "基本名稱", '
                    '"物品類別", "物品等級", weight, '
                    '"動態資料1", "log等級", "說明定義", '
                    '"可使用", _pak) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (str(ITEM_CAJA_55), '8756', 'Lvl 55 Equipment Box', '紅包', '55', '10',
                     str(ITEM_CAJA_55), '80', _DESC_CAJA_55, '是', 'update26'))
                con.commit()
                log.info("Item %d (Lvl 55 Equipment Box) registrado en corpus/content.db", ITEM_CAJA_55)
            for iid, _, icono, apariencia, nombre, ranura, sexo in PD_INVIERNO + PD_HUNTER:
                if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(iid),)).fetchone():
                    cols = {'id': str(iid), '原型介面': str(icono), '原型外觀': str(apariencia), '基本名稱': nombre,
                            '物品類別': '紙娃娃', '綁定次數': '1', 'log等級': '80', '裝備綁定': '是', '_pak': 'update26'}
                    if ranura:
                        cols.update({'男女裝備': sexo, ranura: '是',
                                     '說明定義': 'Male gear.' if sexo == '限男性' else 'Female gear.'})
                    else:
                        cols.update({'動態資料1': '50020', '右手裝備': '是', '左手裝備': '是'})
                    con.execute('INSERT INTO item9 (%s) VALUES (%s)' % (', '.join('"%s"' % k for k in cols),
                                                                       ', '.join('?' * len(cols))), tuple(cols.values()))
                    con.commit()
                    log.info("Item %d (%s, PD normal) registrado en corpus/content.db", iid, nombre)
            if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(ITEM_MONEDA_MONTURA),)).fetchone():
                con.execute(
                    'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", weight, "log等級", "說明定義", "可堆疊", _pak) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (str(ITEM_MONEDA_MONTURA), '30691', 'Mount Coin', '一般', '1', '60', _DESC_MONEDA_MONTURA, '是',
                     'update26'))
                con.commit()
                log.info("Item %d (Mount Coin) registrado en corpus/content.db", ITEM_MONEDA_MONTURA)
            if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(ITEM_HONOR),)).fetchone():
                con.execute(
                    'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", weight, "log等級", "說明定義", "可堆疊", _pak) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (str(ITEM_HONOR), '9515', 'Honor Point', '一般', '0', '1', _DESC_HONOR, '是', 'update26'))
                con.commit()
                log.info("Item %d (Honor Point) registrado en corpus/content.db", ITEM_HONOR)
            for _c_tr in _cargas_trade_routes():
                if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(_c_tr['item']),)).fetchone():
                    con.execute(
                        'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", weight, "log等級", "不可交易", _pak) '
                        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                        (str(_c_tr['item']), str(_c_tr['icono']), _c_tr['nombre'], '一般', '1', '60', '是', 'update26'))
                    con.commit()
                    log.info("Item %d (%s, Trade Routes) registrado en corpus/content.db", _c_tr['item'], _c_tr['nombre'])
            for iid, _, nombre, _ in MALETAS_INVIERNO:
                if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(iid),)).fetchone():
                    con.execute(
                        'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", weight, "動態資料1", "log等級", '
                        '"說明定義", "可使用", _pak) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (str(iid), '28836', nombre, '紅包', '10', str(iid), '80',
                         'Open it to get one Winter Holiday PD item at random (appearance only, no stats).', '是',
                         'update26'))
                    con.commit()
                    log.info("Item %d (%s) registrado en corpus/content.db", iid, nombre)
            for aura in AURAS_LOW:
                iid, icono, nombre, mid, _, _, _, _, desc = aura
                if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(iid),)).fetchone():
                    con.execute(
                        'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", "常駐法術", weight, '
                        '"log等級", "說明定義", "不可交易", "可使用", "不可存倉庫", _pak) '
                        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (str(iid), str(icono), nombre, '一般', str(mid), '1', '70', 'Right-click to use. ' + desc,
                         '是', '是', '是', 'update26'))
                    con.commit()
                    log.info("Item %d (%s) registrado en corpus/content.db", iid, nombre)
            cols9 = {c[1] for c in con.execute('pragma table_info(item9)')}
            for pieza in SET_RECOLECTOR:
                fila = {k: v for k, v in pieza['fila'].items() if k in cols9}
                viejo = con.execute('SELECT "基本名稱", "負重" FROM item9 WHERE id = ?', (str(pieza['id']),)).fetchone()
                if viejo and tuple(viejo) != (fila.get('基本名稱'), fila.get('負重')):
                    con.execute('DELETE FROM item9 WHERE id = ?', (str(pieza['id']),))
                    viejo = None
                if not viejo:
                    con.execute('INSERT INTO item9 (%s) VALUES (%s)' % (', '.join('"%s"' % k for k in fila),
                                                                       ', '.join('?' * len(fila))), tuple(fila.values()))
                    con.commit()
                    log.info("Item %d (%s) registrado en corpus/content.db", pieza['id'], pieza['nombre'])
            for bolsa in LUCKY_BAGS_MALL:
                fila = con.execute('SELECT "動態資料1", "說明定義" FROM item9 WHERE id = ?', (str(bolsa['id']),)).fetchone()
                if fila and tuple(fila) != (str(bolsa.get('tabla', bolsa['id'])), bolsa['descripcion']):
                    con.execute('DELETE FROM item9 WHERE id = ?', (str(bolsa['id']),))   # regenerada: va de nuevo
                    fila = None
                if not fila:
                    con.execute(
                        'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", "物品等級", weight, '
                        '"動態資料1", "log等級", "說明定義", "可使用", _pak) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (str(bolsa['id']), str(bolsa.get('icono', ICONO_LUCKY_BAG)), bolsa['nombre'], '紅包', str(bolsa['nivel']), '10',
                         str(bolsa.get('tabla', bolsa['id'])), '80', bolsa['descripcion'], '是', 'update26'))
                    con.commit()
                    log.info("Item %d (%s) registrado en corpus/content.db", bolsa['id'], bolsa['nombre'])
            for iid, (nombre, _) in MALETAS_PD.items():
                if not con.execute('SELECT id FROM item9 WHERE id = ?', (str(iid),)).fetchone():
                    con.execute(
                        'INSERT INTO item9 (id, "原型介面", "基本名稱", "物品類別", weight, '
                        '"動態資料1", "log等級", "說明定義", "可使用", _pak) '
                        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (str(iid), '8967', nombre, '紅包', '10', str(iid), '80', _DESC_MALETA_PD,
                         '是', 'update26'))
                    con.commit()
                    log.info("Item %d (%s) registrado en corpus/content.db", iid, nombre)
            con.close()
        except Exception as e:
            log.warning(f"No se pudo registrar 83266 en content.db: {e}")

    # 3. server/plantillas/client_tables.json
    f_json = pathlib.Path(__file__).parent / 'plantillas' / 'client_tables.json'
    if f_json.exists():
        try:
            raw = json.loads(f_json.read_text(encoding='utf-8'))
            nombres = raw.get('item_names')
            propios = {'83266': 'Rank Promotion Medal', str(ITEM_CAJA_55): 'Lvl 55 Equipment Box'}
            propios.update({str(i): n for i, (n, _) in MALETAS_PD.items()})
            propios.update({str(aura[0]): aura[2] for aura in AURAS_LOW})
            propios.update({str(pieza[0]): pieza[4] for pieza in PD_INVIERNO})
            propios.update({str(maleta[0]): maleta[2] for maleta in MALETAS_INVIERNO})
            propios[str(ITEM_MONEDA_MONTURA)] = 'Mount Coin'
            propios[str(ITEM_HONOR)] = 'Honor Point'
            propios.update({str(c['item']): c['nombre'] for c in _cargas_trade_routes()})
            propios.update({str(b['id']): b['nombre'] for b in LUCKY_BAGS_MALL})
            propios.update({str(p['id']): p['nombre'] for p in SET_RECOLECTOR})
            if isinstance(nombres, dict) and any(k not in nombres for k in propios):
                for k, n in propios.items():
                    nombres.setdefault(k, n)
                f_json.write_text(json.dumps(raw, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        except Exception:
            pass


def actualizar_pak_cliente(pak_path: pathlib.Path, reemplazos: dict) -> bool:
    """Reemplaza archivos dentro de un archivo .pak (formato OD\\x05\\x06 de Angel.exe).
    reemplazos: {'MAP\\\\MAP041.MPC': bytes_nuevos, 'SETTING\\\\ENG\\\\ITEM9.XML': bytes_nuevos}
    """
    if not pak_path.exists():
        return False
    _asegurar_bak(pak_path)
    data = pak_path.read_bytes()
    eocd = bytearray(data[-22:])
    if eocd[:4] != b'OD\x05\x06':
        log.warning(f"{pak_path} no tiene firma OD\\x05\\x06")
        return False
    for i in range(4, 22):
        eocd[i] ^= (3 * i - 91) & 0xFF
    # El tamano comprimido del directorio es u32 (data1, update3, UPDATE4..11
    # pasan de 65535) y los dos contadores de entradas no siempre coinciden
    # (UPDATE14..20 llevan el segundo a 0): se conservan tal cual.
    comp_cd_size, disk_entries, total_entries, cd_size, cd_offset, comment_len = struct.unpack('<IHHIIH', eocd[4:22])
    cd_raw = bytearray(data[cd_offset + 4 : cd_offset + 4 + comp_cd_size])
    cd_raw[0] ^= 0x7A
    cd = bytearray(zlib.decompress(bytes(cd_raw)))

    # Verificar si los reemplazos ya estan aplicados (comparando CRC32 y usize)
    mapa_norm = {k.upper().replace('/', '\\'): v for k, v in reemplazos.items()}
    pendientes = {}
    off = 0
    entradas = []
    while off < len(cd):
        sig, ver_made, ver_need, flags, method, mtime, mdate, crc, csize, usize, fn_len, ex_len, cm_len, disk, iattr, eattr, lhoff = struct.unpack_from('<IHHHHHHIIIHHHHHII', cd, off)
        fname = cd[off + 46 : off + 46 + fn_len].decode('ascii', errors='ignore')
        key = fname.upper().replace('/', '\\')
        if key in mapa_norm:
            nuevo_raw = mapa_norm[key]
            nuevo_crc = zlib.crc32(nuevo_raw) & 0xFFFFFFFF
            if crc != nuevo_crc or usize != len(nuevo_raw):
                pendientes[key] = (nuevo_raw, nuevo_crc)
        entradas.append((off, fn_len, ex_len, cm_len, key))
        off += 46 + fn_len + ex_len + cm_len

    if not pendientes:
        return True

    # Escribir los nuevos bloques comprimidos al final de la zona de datos (en cd_offset)
    cuerpo_datos = bytearray(data[:cd_offset])
    for off, fn_len, ex_len, cm_len, key in entradas:
        if key in pendientes:
            nuevo_raw, nuevo_crc = pendientes[key]
            c_obj = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15)
            comp_bytes = c_obj.compress(nuevo_raw) + c_obj.flush()
            nuevo_lhoff = len(cuerpo_datos)
            cuerpo_datos.extend(comp_bytes)
            # Actualizar crc (+16), csize (+20), usize (+24) y lhoff (+42) en la entrada del Central Directory
            struct.pack_into('<III', cd, off + 16, nuevo_crc, len(comp_bytes), len(nuevo_raw))
            struct.pack_into('<I', cd, off + 42, nuevo_lhoff)

    # Comprimir el nuevo Central Directory con zlib estandar y XOR 0x7A en el primer byte
    cd_comp = bytearray(zlib.compress(bytes(cd)))
    cd_comp[0] ^= 0x7A
    nuevo_cd_offset = len(cuerpo_datos)

    nuevo_eocd = bytearray(b'OD\x05\x06' + struct.pack(
        '<IHHIIH',
        len(cd_comp),
        disk_entries,
        total_entries,
        len(cd),
        nuevo_cd_offset,
        comment_len
    ))
    for i in range(4, 22):
        nuevo_eocd[i] ^= (3 * i - 91) & 0xFF

    salida = bytes(cuerpo_datos) + b'OD\x05\x06' + bytes(cd_comp) + bytes(nuevo_eocd)
    pak_path.write_bytes(salida)
    log.info(f"Actualizado {pak_path.name}: {list(pendientes.keys())}")
    return True


def _entradas_pak(pak_path: pathlib.Path) -> set:
    """Nombres (en mayusculas, con \\) que trae el pak; solo lee su directorio."""
    with open(pak_path, 'rb') as f:
        f.seek(-22, 2)
        eocd = bytearray(f.read(22))
        if eocd[:4] != b'OD\x05\x06':
            return set()
        for i in range(4, 22):
            eocd[i] ^= (3 * i - 91) & 0xFF
        comp, _, _, _, cd_offset, _ = struct.unpack('<IHHIIH', eocd[4:22])
        f.seek(cd_offset + 4)
        raw = bytearray(f.read(comp))
    raw[0] ^= 0x7A
    cd, off, salida = zlib.decompress(bytes(raw)), 0, set()
    while off + 46 <= len(cd):
        fn_len, ex_len, cm_len = struct.unpack_from('<HHH', cd, off + 28)
        salida.add(cd[off + 46:off + 46 + fn_len].decode('ascii', 'ignore').upper().replace('/', '\\'))
        off += 46 + fn_len + ex_len + cm_len
    return salida


def indice_paks(ruta_cli: pathlib.Path) -> dict:
    """{nombre: pak} con el pak del que el cliente lee cada archivo: el de
    numero mas alto que lo trae (update26 no trae item.xml..item4.xml)."""
    import paks_cliente
    import parche
    indice = {}
    # El update27.pak es el parche que se genera A PARTIR de los demas: no
    # cuenta como origen, o se acabaria parcheando el propio parche.
    paks = sorted((p for p in ruta_cli.iterdir()
                   if p.suffix.lower() == '.pak' and paks_cliente.numero(p.name) >= -1
                   and p.name.lower() != parche.NOMBRE_PAK),
                  key=lambda p: paks_cliente.numero(p.name))
    for pak in paks:
        try:
            for nombre in _entradas_pak(pak):
                indice[nombre] = pak
        except Exception as e:
            log.warning(f"No se pudo leer el indice de {pak.name}: {e}")
    return indice


def _extraer_archivo_pak(pak_path: pathlib.Path, nombre_buscado: str) -> bytes:
    """Extrae un archivo descomprimido desde un .pak (formato OD\\x05\\x06)."""
    if not pak_path.exists():
        return b''
    data = pak_path.read_bytes()
    eocd = bytearray(data[-22:])
    if eocd[:4] != b'OD\x05\x06':
        return b''
    for i in range(4, 22):
        eocd[i] ^= (3 * i - 91) & 0xFF
    comp_cd_size, _, _, _, cd_offset, _ = struct.unpack('<IHHIIH', eocd[4:22])
    cd_raw = bytearray(data[cd_offset + 4 : cd_offset + 4 + comp_cd_size])
    cd_raw[0] ^= 0x7A
    cd = zlib.decompress(bytes(cd_raw))
    objetivo = nombre_buscado.upper().replace('/', '\\')
    off = 0
    while off < len(cd):
        sig, ver_made, ver_need, flags, method, mtime, mdate, crc, csize, usize, fn_len, ex_len, cm_len, disk, iattr, eattr, lhoff = struct.unpack_from('<IHHHHHHIIIHHHHHII', cd, off)
        fname = cd[off + 46 : off + 46 + fn_len].decode('ascii', errors='ignore').upper().replace('/', '\\')
        if fname == objetivo:
            return zlib.decompress(data[lhoff : lhoff + csize], -15)
        off += 46 + fn_len + ex_len + cm_len
    return b''


def _extraer_varios_pak(pak_path: pathlib.Path, nombres) -> dict:
    """Como _extraer_archivo_pak pero leyendo el pak una sola vez: {nombre: bytes}."""
    if not pak_path.exists():
        return {}
    data = pak_path.read_bytes()
    eocd = bytearray(data[-22:])
    if eocd[:4] != b'OD\x05\x06':
        return {}
    for i in range(4, 22):
        eocd[i] ^= (3 * i - 91) & 0xFF
    comp_cd_size, _, _, _, cd_offset, _ = struct.unpack('<IHHIIH', eocd[4:22])
    cd_raw = bytearray(data[cd_offset + 4: cd_offset + 4 + comp_cd_size])
    cd_raw[0] ^= 0x7A
    cd = zlib.decompress(bytes(cd_raw))
    buscados = {n.upper().replace('/', '\\') for n in nombres}
    salida, off = {}, 0
    while off + 46 <= len(cd):
        csize, _usize, fn_len, ex_len, cm_len = struct.unpack_from('<IIHHH', cd, off + 20)
        lhoff = struct.unpack_from('<I', cd, off + 42)[0]
        fname = cd[off + 46: off + 46 + fn_len].decode('ascii', errors='ignore').upper().replace('/', '\\')
        if fname in buscados:
            salida[fname] = zlib.decompress(data[lhoff: lhoff + csize], -15)
        off += 46 + fn_len + ex_len + cm_len
    return salida


def _quitar_npcs_xml_bytes(xml_bytes: bytes, ocultos) -> bytes:
    """Quita de un sp_*.xml las lineas <npc .../> cuyo (map, id) esta en `ocultos`."""
    txt = xml_bytes.decode('utf-8', errors='ignore')
    quitadas = []

    def _linea(m):
        tag = m.group(0)
        ident = re.search(r'\sid="(\d+)"', tag)
        mapa = re.search(r'\smap="(\d+)"', tag)
        if ident and mapa and (int(mapa.group(1)), int(ident.group(1))) in ocultos:
            quitadas.append(tag)
            return ''
        return tag

    nuevo = re.sub(r'<npc\b[^>]*/>', _linea, txt)
    return nuevo.encode('utf-8') if quitadas else xml_bytes


def npcs_ocultos_cliente() -> set:
    """{(mapa, npc)} de configuracion.NPCS_OCULTOS dados por numero."""
    return {(int(m), int(n)) for m, lista in (getattr(_cf, 'NPCS_OCULTOS', None) or {}).items()
            for n in lista if isinstance(n, int) or str(n).isdigit()}


def _obtener_decorado_archivo(nombre_archivo: str) -> bytes:
    """Devuelve los bytes descomprimidos del mapa de decoracion solicitado."""
    dir_p = pathlib.Path(__file__).parent / 'plantillas' / 'mapas_estacion'
    f_zlib = dir_p / f'{nombre_archivo}.zlib'
    if f_zlib.exists():
        try:
            return zlib.decompress(f_zlib.read_bytes())
        except Exception:
            pass
    f_crudo = dir_p / nombre_archivo
    if f_crudo.exists():
        return f_crudo.read_bytes()
    f_src = FUENTES_DECORADOS.get(nombre_archivo)
    if f_src and f_src.exists():
        return f_src.read_bytes()
    return b''


def _obtener_decorado(modo_Norm: str) -> bytes:
    """Compatibilidad: decorado de Lyceum (escena 41) para esa estacion."""
    dec = CONFIG_ESTACION.get(modo_Norm, {}).get(41, (None, ''))[0]
    return _obtener_decorado_archivo(dec.split('\\')[-1]) if dec else b''


def _parchear_stage_xml(raw: bytes, modo_Norm: str) -> bytes:
    """Deja las escenas de Lyceum, ciudades y Palm Base con el decorado y clima de esa estacion."""
    cfg = CONFIG_ESTACION.get(modo_Norm, CONFIG_ESTACION['normal'])
    txt = raw.decode('utf-8', errors='ignore')
    for sid, (decorado, clima) in cfg.items():
        pat = rf'<場景\s+[^>]*?編號="{sid}"[^>]*?/>'
        m = re.search(pat, txt)
        if not m:
            continue
        tag = m.group(0)
        # fuera el decorado previo si habia
        tag = re.sub(r'\s*裝飾地圖檔="[^"]*"', '', tag)
        # clima
        if '天氣=' in tag:
            tag = re.sub(r'天氣="[^"]*"', f'天氣="{clima}"', tag)
        else:
            tag = tag.replace('/>', f'天氣="{clima}" />')
        # decorado si corresponde
        if decorado:
            tag = re.sub(
                r'(地圖檔="[^"]*")',
                lambda mm: mm.group(1) + f' 裝飾地圖檔="{decorado}"',
                tag,
                count=1
            )
        txt = txt[:m.start()] + tag + txt[m.end():]
    return txt.encode('utf-8')


def _restaurar_sombra_totems_obd_bytes(raw: bytes) -> bytes:
    """Deshacer exclusivamente el ajuste de sombra descartado del 21/10.

    Restaurar solo la linea exacta que dejo ese parche en 60237..60240,
    manteniendo otras personalizaciones y los nombres Big5 intactos.
    """
    def objeto(match):
        block = match.group(0)
        if not re.search(rb'(?m)^Sequence[ \t]*=[ \t]*602(?:37|38|39|40)[ \t]*\r?$', block):
            return block
        if not re.search(rb'(?m)^Process[ \t]*=[ \t]*SERV_CLASS_TOTEMOBJ[ \t]*\r?$', block):
            return block

        def flags(match_flags):
            line = match_flags.group(0)
            if line == b'Flags = SP_ATTRIB_DISTURB, SP_ATTRIB_HITTEST, SP_ATTRIB_BIAS':
                return line.replace(b'SP_ATTRIB_BIAS', b'SP_ATTRIB_SHADOW, SP_ATTRIB_BIAS')
            return line

        return re.sub(rb'(?m)^Flags[ \t]*=[^\r\n]*', flags, block)

    return re.sub(rb'(?ms)^\[OBJECT\][ \t]*\r?\n.*?(?=^\[|\Z)', objeto, raw)


def aplicar_modo_estacion(modo: str = None) -> str:
    """Aplica la estacion en Lyceum, las cuatro ciudades y Palm Base,
    y el item custom 83266 en el cliente local."""
    registrar_medalla_en_servidor()
    modo_Norm = (modo or getattr(_cf, 'MODO_ESTACION', 'normal') or 'normal').strip().lower()
    if modo_Norm not in CONFIG_ESTACION:
        modo_Norm = 'normal'
    _cf.MODO_ESTACION = modo_Norm

    ruta_cli = ruta_cliente()
    if not ruta_cli.exists():
        return modo_Norm
    pak26 = ruta_cli / 'update26.pak'
    if not pak26.exists():
        return modo_Norm
    bak26 = _asegurar_bak(pak26)
    reemplazos = {}

    # Retirar el experimento de sombra, tambien si ya se aplico al cliente.
    # No restaurar el .pak entero: conservar otras modificaciones locales.
    raw_obd = _extraer_archivo_pak(pak26, r'SETTING\SERVER.OBD')
    if raw_obd:
        patched_obd = _restaurar_sombra_totems_obd_bytes(raw_obd)
        if patched_obd != raw_obd:
            reemplazos[r'SETTING\SERVER.OBD'] = patched_obd

    # Tablas de items: conservar el consumible custom, permitir vender a NPC
    # el equipo ligado de recompensa sin volverlo comerciable entre jugadores
    # y las descripciones de configuracion. Cada item*.xml va al pak del que
    # lo lee el cliente: update26 solo trae item5..item9.
    indice = indice_paks(ruta_cli)
    otros_paks = {}
    apilables = apilables_del_mall()
    for numero in range(1, 10):
        nombre = 'item.xml' if numero == 1 else f'item{numero}.xml'
        ruta_pak = rf'SETTING\ENG\{nombre.upper()}'
        pak_item = indice.get(ruta_pak, pak26)
        bak_item = pak_item.with_name(pak_item.name + '.bak')
        f_item = (RAIZ_PROYECTO / 'extracted_paks' / 'update26' /
                  'setting' / 'eng' / nombre)
        raw_item = (f_item.read_bytes() if f_item.exists()
                    else _extraer_archivo_pak(
                        bak_item if bak_item.exists() else pak_item, ruta_pak))
        if not raw_item:
            continue
        if numero == 9:
            raw_item = _parchear_item9_xml_bytes(raw_item)
        raw_item = _parchear_equipo_ligado_vendible_xml_bytes(raw_item)
        raw_item = _parchear_venta_por_nivel_xml_bytes(raw_item)
        raw_item = _parchear_descripciones_xml_bytes(raw_item)
        raw_item = _parchear_apilables_xml_bytes(raw_item, apilables)
        raw_item = _parchear_monturas_reemplazadas_xml_bytes(raw_item)
        if pak_item == pak26:
            reemplazos[ruta_pak] = raw_item
        else:
            otros_paks.setdefault(pak_item, {})[ruta_pak] = raw_item

    # El texto del icono de los buffs sale del 說明 de magic.xml.
    if True:            # siempre: magias propias y cast rapido; las descripciones solo si hay
        ruta_pak = r'SETTING\ENG\MAGIC.XML'
        pak_mag = indice.get(ruta_pak, pak26)
        bak_mag = pak_mag.with_name(pak_mag.name + '.bak')
        f_mag = RAIZ_PROYECTO / 'extracted_paks' / 'update26' / 'setting' / 'eng' / 'magic.xml'
        raw_mag = (f_mag.read_bytes() if f_mag.exists()
                   else _extraer_archivo_pak(bak_mag if bak_mag.exists() else pak_mag, ruta_pak))
        if raw_mag:
            raw_mag = _parchear_magias_propias_xml_bytes(raw_mag)
            raw_mag = _parchear_cast_rapido_xml_bytes(raw_mag)
            raw_mag = _parchear_cartas_hora_xml_bytes(raw_mag)
            raw_mag = _parchear_sp_barato_xml_bytes(raw_mag)
            raw_mag = _parchear_aoe_arma_xml_bytes(raw_mag)
            raw_mag = _parchear_descripciones_xml_bytes(raw_mag, '法術', '說明', 'DESCRIPCIONES_MAGIAS')
            if pak_mag == pak26:
                reemplazos[ruta_pak] = raw_mag
            else:
                otros_paks.setdefault(pak_mag, {})[ruta_pak] = raw_mag

    # Textos propios de msg.xml (los menus del Guild Clerk de Trade Routes). Siempre desde el original (.bak).
    ruta_pak = r'SETTING\ENG\MSG.XML'
    pak_msg = indice.get(ruta_pak, pak26)
    bak_msg = pak_msg.with_name(pak_msg.name + '.bak')
    raw_msg = _extraer_archivo_pak(bak_msg if bak_msg.exists() else pak_msg, ruta_pak)
    if raw_msg:
        raw_msg = _parchear_msg_propios_xml_bytes(raw_msg)
        if pak_msg == pak26:
            reemplazos[ruta_pak] = raw_msg
        else:
            otros_paks.setdefault(pak_msg, {})[ruta_pak] = raw_msg

    # NPCs de eventos que el cliente pinta solo desde sus sp*.xml: se quitan
    # los de NPCS_OCULTOS partiendo SIEMPRE del original (.bak), asi que al
    # sacar uno de la lista vuelve a salir.
    ocultos = npcs_ocultos_cliente()
    sp_por_pak = {}
    for nombre, pak in indice.items():
        if re.fullmatch(r'SETTING\\(ENG\\)?SP[^\\]*\.XML', nombre):
            sp_por_pak.setdefault(pak, []).append(nombre)
    for pak, nombres in sp_por_pak.items():
        bak = pak.with_name(pak.name + '.bak')
        originales = _extraer_varios_pak(bak if bak.exists() else pak, nombres)
        actuales = _extraer_varios_pak(pak, nombres) if bak.exists() else originales
        for nombre in nombres:
            orig = originales.get(nombre)
            if not orig:
                continue
            nuevo = _quitar_npcs_xml_bytes(orig, ocultos) if ocultos else orig
            if nuevo == actuales.get(nombre):
                continue
            _asegurar_bak(pak)
            (reemplazos if pak == pak26 else otros_paks.setdefault(pak, {}))[nombre] = nuevo

    # La estacion en stage.xml: se parte SIEMPRE del original del .bak
    raw_stage = _extraer_archivo_pak(bak26 if bak26.exists() else pak26,
                                     r'SETTING\ENG\STAGE.XML')
    if raw_stage:
        reemplazos[r'SETTING\ENG\STAGE.XML'] = _parchear_stage_xml(raw_stage, modo_Norm)

    # Angel Pass y Event News, tambien desde el original del .bak.
    for ruta_pak, parche in ((r'SETTING\BATTLEPASS.XML', _parchear_battlepass_xml_bytes),
                             (r'SETTING\ENG\ACTIVITYURL.XML', _parchear_activityurl_xml_bytes)):
        raw = _extraer_archivo_pak(bak26 if bak26.exists() else pak26, ruta_pak)
        if raw:
            reemplazos[ruta_pak] = parche(raw)

    # Los mapas de decoracion van sueltos en map\, que el cliente lee antes que los paks
    dir_map = ruta_cli / 'map'
    try:
        dir_map.mkdir(parents=True, exist_ok=True)
        cfg_modo = CONFIG_ESTACION.get(modo_Norm, CONFIG_ESTACION['normal'])
        archivos_activos = {dec.split('\\')[-1] for dec, _ in cfg_modo.values() if dec}

        # 1. Limpiar decorados de estaciones no activas para que el cliente no pinte mapas viejos
        for dec_file in TODOS_DECORADOS:
            if dec_file not in archivos_activos:
                f_del = dir_map / dec_file
                if f_del.exists():
                    try:
                        f_del.unlink()
                        log.info(f'Quitado decorado no activo: {dec_file}')
                    except Exception:
                        pass

        # 2. Asegurar decorados activos de la estacion seleccionada
        for dec_file in archivos_activos:
            f_dst = dir_map / dec_file
            deco = _obtener_decorado_archivo(dec_file)
            if deco:
                if not f_dst.exists() or f_dst.stat().st_size != len(deco):
                    f_dst.write_bytes(deco)
                    log.info(f'Aplicado decorado de estacion {modo_Norm}: {dec_file}')
    except Exception as e:
        log.warning(f'Error gestionando mapas en {dir_map}: {e}')

    for pak, cambios in [(pak26, reemplazos)] + list(otros_paks.items()):
        if not cambios:
            continue
        try:
            actualizar_pak_cliente(pak, cambios)
        except Exception as e:
            log.warning(f"No se pudo actualizar {pak} (quiza el juego o el editor de mapas "
                        f"esta abierto): {e}")
    return modo_Norm


def parchear_launcher():
    """Parchea C:\\AO\\Angels Online\\START.EXE y reg.ini (creando .bak antes)
    para que el launcher apunte a 127.0.0.1 y muestre el panel local."""
    ruta_cli = ruta_cliente()
    if not ruta_cli.exists():
        return

    puerto_ftp = int(getattr(_cf, 'PUERTO_UPDATE_FTP', 2121))
    puerto_http = int(getattr(_cf, 'PUERTO_UPDATE_HTTP', 8280))

    # 1. reg.ini
    reg_ini = ruta_cli / 'reg.ini'
    if reg_ini.exists():
        _asegurar_bak(reg_ini)
        txt_reg = (
            "[PROFILE]\r\n"
            "GameName = Angels Online\r\n"
            "Version = 8.5.1.0\r\n"
            "GameDir = ./\r\n"
            "LoaderVer = 1.7\r\n"
            "PassiveMode = 1\r\n"
            "UpdateIP = 127.0.0.1\r\n"
            f"UpdatePort = {puerto_ftp}\r\n"
        )
        if reg_ini.read_text(encoding='utf-8', errors='ignore') != txt_reg:
            reg_ini.write_text(txt_reg, encoding='utf-8')
            log.info(f"Actualizado {reg_ini} -> 127.0.0.1:{puerto_ftp}")

    # 2. START.EXE
    start_exe = ruta_cli / 'START.EXE'
    if start_exe.exists():
        _asegurar_bak(start_exe)
        raw = bytearray(start_exe.read_bytes())
        cambiado = False

        # Puerto por defecto en .data (0x07E004)
        if len(raw) >= 0x07E030:
            p_act = struct.unpack_from('<I', raw, 0x07E004)[0]
            if p_act != puerto_ftp:
                struct.pack_into('<I', raw, 0x07E004, puerto_ftp)
                cambiado = True

            # IP por defecto en .data (0x07E008, 20 bytes)
            ip_bytes = b'127.0.0.1\x00'.ljust(20, b'\x00')
            if raw[0x07E008:0x07E008 + 20] != ip_bytes:
                raw[0x07E008:0x07E008 + 20] = ip_bytes
                cambiado = True

            # IP fallback en .rdata (0x0686E4, 20 bytes)
            if raw[0x0686E4:0x0686E4 + 20] != ip_bytes:
                raw[0x0686E4:0x0686E4 + 20] = ip_bytes
                cambiado = True

            # URL del navegador embebido en .rdata (0x0688C8, 28 bytes: "http://ao.igg.com/patch.php\x00")
            url_local = f"http://127.0.0.1:{puerto_http}/p.htm".encode('ascii')
            if len(url_local) < 28:
                url_padded = url_local + b'\x00' * (28 - len(url_local))
                if raw[0x0688C8:0x0688C8 + 28] != url_padded:
                    raw[0x0688C8:0x0688C8 + 28] = url_padded
                    cambiado = True

            # Timer 1 (0x005638) y Timer 2 (0x0063F5) a 50ms para respuesta instantanea
            if raw[0x005638:0x00563C] != b'\x32\x00\x00\x00':
                raw[0x005638:0x00563C] = b'\x32\x00\x00\x00'
                cambiado = True
            if raw[0x0063F5:0x0063F9] != b'\x32\x00\x00\x00':
                raw[0x0063F5:0x0063F9] = b'\x32\x00\x00\x00'
                cambiado = True

            # En CUpdater::ThreadProc (VA 0x0040EFD5 / raw 0x00E3D5):
            # Marcar estado 4 ("You have the latest version.") y completado ([esi+4]=1, [esi+5]=0)
            # al instante sin bloquearse esperando en WinInet FTP
            parche_ready = bytes.fromhex('6a048bcee8d2a2ffffc6460401c6460500eb2390')
            if raw[0x00E3D5:0x00E3D5 + 20] != parche_ready:
                raw[0x00E3D5:0x00E3D5 + 20] = parche_ready
                cambiado = True

            # Recurso de cadena 24 ("angel.dat" en UTF-16LE en 0x168258).
            # En el cliente oficial, START.EXE lanza "./angel.dat" (el ejecutable PE nativo).
            # Aseguramos "angel.dat" para no depender de ningun Angel.exe externo en la carpeta.
            str_angel_dat = 'angel.dat'.encode('utf-16le')
            if len(raw) >= 0x168258 + len(str_angel_dat):
                if raw[0x168258:0x168258 + len(str_angel_dat)] != str_angel_dat:
                    raw[0x168258:0x168258 + len(str_angel_dat)] = str_angel_dat
                    cambiado = True

        if cambiado:
            try:
                start_exe.write_bytes(bytes(raw))
                log.info(f"Parcheado {start_exe} -> listo al instante, HTTP 127.0.0.1:{puerto_http} -> angel.dat")
            except Exception as e:
                log.warning(f"No se pudo parchear {start_exe} (quiza esta en ejecucion): {e}")


async def _manejar_actualizacion(reader: asyncio.StreamReader,
                                 writer: asyncio.StreamWriter):
    """Atiende a los DOS launchers en el mismo puerto, oliendo el protocolo.

    POR QUE. El START.EXE de IGG parchea por FTP y el de Global, que es el
    mismo programa rehecho con VS2022, parchea por HTTP. Medido con una sonda
    en el 2121, lo primero que manda el de Global es:

        GET /alog-patch/version.ini HTTP/1.1
        User-Agent: test app
        Host: 127.0.0.1:2121

    o sea que respeta UpdatePort pero habla otra cosa. Poner cada uno en su
    puerto obligaria a tener dos reg.ini distintos, asi que se distinguen
    solos: en FTP manda el SERVIDOR primero -- el 220 de saludo -- y en HTTP
    manda el CLIENTE. Se espera medio segundo a ver si alguien habla; si
    habla, es HTTP, y si calla, es FTP y se le saluda como siempre.

    Medio segundo no se nota: los dos estan en 127.0.0.1 y el de HTTP manda
    la peticion pegada al connect.
    """
    try:
        primero = await asyncio.wait_for(reader.read(4096), timeout=0.5)
    except asyncio.TimeoutError:
        primero = b''
    except Exception:
        primero = b''
    if primero[:4].upper() in (b'GET ', b'HEAD', b'POST'):
        await _manejar_http_parche(primero, writer)
        return
    await _manejar_ftp(reader, writer, primero)


async def _manejar_http_parche(peticion: bytes, writer: asyncio.StreamWriter):
    """Sirve por HTTP el ini de version que pide el launcher de Global.

    Pide /alog-patch/version.ini, pero el nombre y la carpeta salen de
    IniURL y UpdateDir y pueden cambiar, asi que no se compara la ruta
    entera: cualquier .ini se contesta con el mismo contenido. Lo que
    importa es el contenido, y resulta ser EL MISMO formato que el
    update3.ini del launcher viejo -- el binario lee INFO\\GameVerFrom,
    INFO\\GameVerTrans, INFO\\LoaderVer, INFO\\LoaderURL, VERSION\\GameVer,
    VERSION\\GameURL y COMPLEXFILE --, asi que vale el generador de siempre.

    Sin esto el launcher saca "Failed to obtain the version", que es lo que
    pasaba: se le estaba contestando 404.
    """
    try:
        linea = peticion.split(b'\r\n', 1)[0].decode('latin-1', 'replace')
        ruta = linea.split(' ')[1] if ' ' in linea else '/'
    except Exception:
        ruta = '/'
    contenido = await _archivo_de_parche_async(ruta)
    if contenido is not None:
        cuerpo = contenido
        tipo = (b'text/plain' if ruta.lower().endswith('.ini') else
                b'application/json; charset=utf-8' if ruta.lower().endswith('.json') else b'application/octet-stream')
        cab = (b'HTTP/1.1 200 OK\r\n'
               b'Content-Type: ' + tipo + b'\r\n'
               b'Content-Length: ' + str(len(cuerpo)).encode('ascii') + b'\r\n'
               b'Connection: close\r\n\r\n')
        log.info('launcher Global: %s -> %d B', ruta, len(cuerpo))
    else:
        cuerpo = b''
        cab = (b'HTTP/1.1 404 Not Found\r\n'
               b'Content-Length: 0\r\nConnection: close\r\n\r\n')
        log.info('launcher Global: %s -> 404', ruta)
    try:
        writer.write(cab + cuerpo)
        await writer.drain()
    except Exception:
        pass
    try:
        writer.close()
    except Exception:
        pass


async def _manejar_ftp(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                       ya_leido: bytes = b''):
    """Mini servidor FTP local para que START.EXE valide update3.ini al instante."""
    pasv_srv = None
    pasv_queue = asyncio.Queue()

    async def _on_data_conn(r_d, w_d):
        await pasv_queue.put((r_d, w_d))

    try:
        writer.write(b"220 Angels Online Local Update Server Ready\r\n")
        await writer.drain()
        # Lo que la olfateada de protocolo ya saco del socket. Con un cliente
        # de FTP normal esto viene vacio -- esperan el 220 antes de hablar --,
        # pero si algun dia llega uno que se adelanta, sus ordenes no se
        # pierden.
        pendiente = ya_leido
        while True:
            if pendiente:
                corte = pendiente.find(b'\n')
                if corte < 0:
                    line, pendiente = pendiente, b''
                else:
                    line, pendiente = pendiente[:corte + 1], pendiente[corte + 1:]
            else:
                line = await asyncio.wait_for(reader.readline(), timeout=15.0)
            if not line:
                break
            cmd_line = line.decode('ascii', errors='ignore').strip()
            if not cmd_line:
                continue
            if os.environ.get('AO_FTP_LATENCIA_MS'):
                await asyncio.sleep(int(os.environ['AO_FTP_LATENCIA_MS']) / 1000.0)  # solo para pruebas
            parts = cmd_line.split(' ', 1)
            cmd = parts[0].upper()
            arg = parts[1].strip() if len(parts) > 1 else ''
            if cmd not in ('USER', 'PASS'):
                log.info('launcher FTP: %s %s', cmd, arg)

            if cmd == 'USER':
                writer.write(b"331 User name okay, need password.\r\n")
            elif cmd == 'PASS':
                writer.write(b"230 User logged in, proceed.\r\n")
            elif cmd == 'SYST':
                writer.write(b"215 UNIX Type: L8\r\n")
            elif cmd in ('PWD', 'XPWD'):
                writer.write(b'257 "/" is current directory.\r\n')
            elif cmd == 'TYPE':
                writer.write(b"200 Type set to I.\r\n")
            elif cmd == 'CWD':
                writer.write(b"250 Directory changed.\r\n")
            elif cmd == 'PASV':
                if pasv_srv:
                    pasv_srv.close()
                pasv_srv = await _abrir_pasivo(_on_data_conn)
                port = pasv_srv.sockets[0].getsockname()[1]
                p1, p2 = port >> 8, port & 0xFF
                ip = _ip_pasiva().replace('.', ',')
                writer.write(f"227 Entering Passive Mode ({ip},{p1},{p2}).\r\n".encode('ascii'))
            elif cmd in ('LIST', 'NLST'):
                import parche
                lineas = [('update3.ini', len(_contenido_update3_ini()))]
                lineas += [(f.name, f.stat().st_size) for f in sorted(parche.DESTINO.glob('*.pak'))]
                # El launcher pide "LIST <archivo>" y toma el tamano de la PRIMERA
                # linea: con la lista entera le llegaba el de update3.ini (160 B) y
                # dejaba de leer a los 3072 B, con el parche cortado. Se contesta
                # solo con el archivo pedido y su tamano real.
                if arg:
                    _pedido = await _archivo_de_parche_async(arg)
                    if _pedido is not None:
                        lineas = [(arg.replace('\\', '/').rstrip('/').rsplit('/', 1)[-1], len(_pedido))]
                writer.write(b"150 Opening ASCII mode data connection for directory list.\r\n")
                await writer.drain()
                r_d, w_d = await asyncio.wait_for(pasv_queue.get(), timeout=5.0)
                if os.environ.get('AO_FTP_DATOS_MS'):
                    await asyncio.sleep(int(os.environ['AO_FTP_DATOS_MS']) / 1000.0)  # solo para pruebas
                w_d.write(''.join(f"-rw-r--r-- 1 owner group {n} Jan 01 00:00 {nom}\r\n"
                                  for nom, n in lineas).encode('ascii'))
                await w_d.drain()
                w_d.close()
                try:
                    await asyncio.wait_for(w_d.wait_closed(), timeout=20.0)
                except Exception:
                    pass
                writer.write(b"226 Transfer complete.\r\n")
            elif cmd == 'SIZE':
                contenido = await _archivo_de_parche_async(arg)
                if contenido is None:
                    writer.write(b"550 File not found.\r\n")
                else:
                    writer.write(f"213 {len(contenido)}\r\n".encode('ascii'))
            elif cmd == 'RETR':
                contenido = await _archivo_de_parche_async(arg)
                if contenido is None:
                    writer.write(b"550 File not found.\r\n")
                else:
                    writer.write(b"150 Opening BINARY mode data connection.\r\n")
                    await writer.drain()
                    r_d, w_d = await asyncio.wait_for(pasv_queue.get(), timeout=5.0)
                    if os.environ.get('AO_FTP_DATOS_MS'):
                        await asyncio.sleep(int(os.environ['AO_FTP_DATOS_MS']) / 1000.0)  # solo para pruebas
                    _pausa =int(os.environ.get('AO_FTP_PAUSA_MS', '0')) / 1000.0
                    if _pausa > 0:
                        for _i in range(0, len(contenido), 16384):
                            w_d.write(contenido[_i:_i + 16384])
                            await w_d.drain()
                            await asyncio.sleep(_pausa)
                    else:
                        w_d.write(contenido)
                        await w_d.drain()
                    w_d.close()
                    # El 226 va DESPUES de que salga el ultimo byte: con un archivo
                    # grande WinInet cierra la lectura al verlo y se queda con lo
                    # que ya habia llegado (el launcher guardaba solo 3072 B).
                    try:
                        await asyncio.wait_for(w_d.wait_closed(), timeout=120.0)
                    except Exception as e:
                        log.info('launcher FTP: la conexion de datos de %s termino con %r', arg, e)
                    if os.environ.get('AO_FTP_226_MS'):
                        await asyncio.sleep(int(os.environ['AO_FTP_226_MS']) / 1000.0)  # solo para pruebas
                    writer.write(b"226 Transfer complete.\r\n")
                    log.info('launcher FTP: enviado %s (%d B)', arg, len(contenido))
            elif cmd == 'QUIT':
                writer.write(b"221 Goodbye.\r\n")
                await writer.drain()
                break
            else:
                writer.write(b"200 OK\r\n")
            await writer.drain()
    except Exception as e:
        log.warning('launcher FTP: sesion cortada por %r', e)
    finally:
        if pasv_srv:
            pasv_srv.close()
        try:
            writer.close()
        except Exception:
            pass


async def _abrir_pasivo(manejador):
    """Abre el puerto de datos del FTP pasivo: uno libre del rango PARCHE_PASV_PUERTOS, o cualquiera si no hay rango."""
    escuchar = getattr(_cf, 'PARCHE_ESCUCHAR', '127.0.0.1') or '127.0.0.1'
    desde, hasta = getattr(_cf, 'PARCHE_PASV_PUERTOS', (0, 0))
    if not desde or hasta < desde:
        return await asyncio.start_server(manejador, escuchar, 0)
    import random
    puertos = list(range(desde, hasta + 1))
    random.shuffle(puertos)
    ultimo = None
    for p in puertos:
        try:
            return await asyncio.start_server(manejador, escuchar, p)
        except OSError as e:
            ultimo = e
    raise ultimo or OSError('sin puertos pasivos libres')


def _contenido_update3_ini() -> bytes:
    """Genera el update3.ini que lee START.EXE.

    START.EXE (0x40D52E) recorre TODAS las secciones [VERSION], cada una con
    GameVer y GameURL, y las compara con el Version del reg.ini; despues lee
    las File de [COMPLEXFILE]. Sin PARCHE_EN_LAUNCHER no se anuncia nada y el
    cliente se da por actualizado, como siempre.
    """
    host = getattr(_cf, 'PARCHE_HOST', '127.0.0.1') or '127.0.0.1'
    version = ''
    trans = '8.5.1.0'
    est = _anuncio_parche()
    if est:
        # Medido contra el START.EXE de IGG (28/10/2026): solo actualiza si
        # GameVerTrans es la version nueva, y GameURL es el NOMBRE del paquete
        # de informacion (el launcher le anade ".pak"). Ver _info_del_parche.
        trans = est['version']
        version = 'GameVer = %s\r\nGameURL = %s\r\n' % (est['version'], _nombre_info(est))
    return (
        "[INFO]\r\n"
        "LoaderVer = 1.7\r\n"
        # LoaderURL se lee DE AQUI, no del reg.ini: el binario de Global pide
        # INFO\LoaderURL del fichero que acaba de bajarse. Por eso ponerlo en
        # el reg.ini no servia de nada y seguia yendo a su host.
        "LoaderURL = %s\r\n"
        "GameVerFrom = 8.5.1.0\r\n"
        "GameVerTrans = %s\r\n"
        "[VERSION]\r\n"
        "%s"
        "[COMPLEXFILE]\r\n" % (host, trans, version)
    ).encode('ascii')


def _ip_pasiva() -> str:
    """La IP que se da en el 227 del FTP: la de PARCHE_HOST (resuelta si es un dominio)."""
    import socket
    host = getattr(_cf, 'PARCHE_HOST', '127.0.0.1') or '127.0.0.1'
    try:
        return socket.gethostbyname(host)
    except OSError:
        return '127.0.0.1'


def _anuncio_parche():
    """El estado del parche si hay que anunciarlo al launcher; si no, None.

    Se anuncia con AO_PARCHE_EN_LAUNCHER=1 (y se puede apagar con
    AO_PARCHE_ANUNCIAR=0). Sin anuncio el launcher se da por actualizado.
    """
    if not getattr(_cf, 'PARCHE_EN_LAUNCHER', False) or os.environ.get('AO_PARCHE_ANUNCIAR') == '0':
        return None
    import parche
    est = parche.estado(parche.DESTINO)
    return est if est.get('version') and parche.entradas() else None


def _nombre_info(est) -> str:
    """GameURL del anuncio: 'u' + la version sin puntos (8.5.1.4 -> u8514)."""
    return 'u' + est['version'].replace('.', '')


# Archivo de relleno que va ULTIMO en la lista del launcher: el instalador del
# launcher falla siempre justo despues de bajar el ultimo archivo, asi que se le
# da uno inofensivo para ese lugar. Termina dentro de update27.pak y el juego lo
# ignora.
RELLENO = ('SHAPE\\LOGO\\ZZ_FIN.TXT', b'fin\r\n')


def entradas_del_launcher() -> dict:
    """Lo que baja el launcher: las entradas del parche mas el relleno final."""
    import parche
    e = dict(parche.entradas())
    e[RELLENO[0]] = RELLENO[1]
    return e


def _info_del_parche(est) -> bytes:
    """El paquete de informacion que el launcher baja como <GameURL>.pak.

    Es un pak (formato OD) con UNA entrada, llamada como el GameURL en mayusculas
    (sin extension), que es un ini: [INFO], y un [VERSION] con Ver, Size, Path y
    una linea File por archivo: "nombre,pak,carpeta,tamano" (separadores coma o
    tabulador). Por cada File el launcher baja <carpeta>/<nombre>.pak (un pak con
    ese archivo) y lo mete en <pak>.pak dentro de la carpeta del juego. Sin esa
    entrada el launcher falla con "Failed to load the latest update information".
    """
    import parche
    host = getattr(_cf, 'PARCHE_HOST', '127.0.0.1') or '127.0.0.1'
    pak_destino = (getattr(_cf, 'PARCHE_PAK_LAUNCHER', '') or est['pak']).rsplit('.', 1)[0]
    lineas, total = [], 0
    for nombre, datos in sorted(entradas_del_launcher().items()):
        carpeta, _, base = nombre.rpartition('\\')
        if not carpeta or ',' in nombre or '\t' in nombre:
            log.warning('parche: %s no se anuncia al launcher (sin carpeta o con coma)', nombre)
            continue
        lineas.append('File = %s,%s,%s,%d\r\n' % (base, pak_destino, carpeta, len(datos)))
        total += len(datos)
    texto = ('[INFO]\r\nLoaderVer = 1.7\r\nLoaderURL = %s\r\nCompress = 1\r\n'
             '[VERSION]\r\nVer = %s\r\nSize = %d\r\nPath = \r\n%s'
             % (host, est['version'], total, ''.join(lineas)))
    return parche.armar_pak({_nombre_info(est).upper(): texto.encode('ascii')})


# EL LAUNCHER PROPIO (launcher/ en el repo, tools/compilar_launcher.py). Pide GET /launcher.json en el mismo puerto de
# parches (2121, que tambien habla HTTP): que version del parche hay, su tamano y sha256, las noticias y su propia
# version para actualizarse solo. Baja update27.pak ENTERO y lo pone siempre en el mismo sitio: sin el limite de
# update28..update31 del START.EXE de IGG, que solo sabia instalar en un pak donde esos archivos aun no estaban.
LAUNCHER_EXE = 'AngelsLauncher.exe'
# EL EXE DEL JUEGO que reparte el launcher (desde la 1.0.3): parches/juego/angel.dat, el descomprimido con el icono y el
# canal 0x01A0 de las ventanas propias (tools/parche_canal_lua.py). Si el del jugador no coincide (sha256), el launcher
# guarda el suyo en respaldo_launcherngel.dat.original y pone este. Sin el archivo no se anuncia nada.
JUEGO_EXE = 'angel.dat'


# (ruta, mtime_ns, tamano) -> sha256: el manifiesto lo pide cada launcher que se abre, y leer y resumir el exe y el
# angel.dat cada vez costaba ~140 ms del bucle principal. Solo se recalcula cuando el archivo cambia.
_SHA_ARCHIVOS = {}


def _sha_archivo(ruta: pathlib.Path):
    """(tamano, sha256) del archivo, recalculado solo si cambio."""
    import hashlib
    st = ruta.stat()
    clave = (str(ruta), st.st_mtime_ns, st.st_size)
    if clave not in _SHA_ARCHIVOS:
        h = hashlib.sha256()
        with open(ruta, 'rb') as f:
            for trozo in iter(lambda: f.read(1 << 20), b''):
                h.update(trozo)
        _SHA_ARCHIVOS[clave] = h.hexdigest()
    return st.st_size, _SHA_ARCHIVOS[clave]


def _manifiesto_launcher() -> bytes:
    import parche
    est = parche.estado(parche.DESTINO)
    m = {'version': est.get('version', ''), 'pak': est.get('pak', parche.NOMBRE_PAK),
         'bytes': int(est.get('bytes') or 0), 'sha256': est.get('sha256', ''), 'noticias': _noticias(),
         # Lo que puede llevar un update28..31 del START.EXE (versiones viejas de este parche y su relleno):
         # el launcher solo retira esos paks si TODO lo que traen esta aqui.
         'archivos': sorted(set(est.get('archivos') or []) | {RELLENO[0]})}
    exe = parche.DESTINO / 'launcher_propio' / LAUNCHER_EXE
    if exe.is_file():
        n, sha = _sha_archivo(exe)
        m['launcher'] = {'archivo': LAUNCHER_EXE, 'bytes': n, 'sha256': sha}
    juego = parche.DESTINO / 'juego' / JUEGO_EXE
    if juego.is_file():
        n, sha = _sha_archivo(juego)
        m['juego'] = {'archivo': JUEGO_EXE, 'bytes': n, 'sha256': sha}
    return json.dumps(m, ensure_ascii=False).encode('utf-8')


async def _archivo_de_parche_async(ruta: str):
    """_archivo_de_parche en un hilo aparte: lee archivos de hasta 26 MB, arma paks y resume hashes, y en el hilo
    principal congelaba el juego a todos mientras alguien abria el launcher."""
    return await asyncio.get_running_loop().run_in_executor(None, _archivo_de_parche, ruta)


def _archivo_de_parche(ruta: str):
    """Lo que pide el launcher: el ini, el paquete de informacion, un archivo del
    parche en su mini-pak, o un archivo de parches/ por su nombre."""
    import parche
    partes = ruta.replace('\\', '/').strip('/').split('?', 1)[0].split('/')
    nombre = partes[-1]
    if nombre.lower() == 'launcher.json':
        return _manifiesto_launcher()
    if len(partes) == 1 and nombre == LAUNCHER_EXE and (parche.DESTINO / 'launcher_propio' / LAUNCHER_EXE).is_file():
        return (parche.DESTINO / 'launcher_propio' / LAUNCHER_EXE).read_bytes()
    if len(partes) == 1 and nombre.lower() == JUEGO_EXE and (parche.DESTINO / 'juego' / JUEGO_EXE).is_file():
        return (parche.DESTINO / 'juego' / JUEGO_EXE).read_bytes()
    if nombre.lower().endswith('.ini'):
        return _contenido_update3_ini()
    est = _anuncio_parche()
    if est and nombre.lower().endswith('.pak'):
        # Paquetes ya hechos (tools/generar_paquetes_launcher.py): el VPS tiene otro
        # zlib que el de la PC y con sus paks el launcher no llegaba a fusionar.
        if not any(p in ('', '.', '..') for p in partes):
            fijo = parche.DESTINO / 'launcher'
            for p in partes:
                fijo = fijo / p
            if fijo.is_file():
                return fijo.read_bytes()
        if len(partes) == 1 and nombre[:-4].lower() == _nombre_info(est):
            return _info_del_parche(est)
        if len(partes) >= 2:
            clave = ('\\'.join(partes[:-1]) + '\\' + nombre[:-4]).upper()
            datos = entradas_del_launcher().get(clave)
            if datos is not None:
                return parche.armar_pak({clave: datos})
    # START.EXE pide GameURL con ".pak" anadido (update27.pak -> update27.pak.pak).
    if nombre.lower().endswith('.pak.pak'):
        nombre = nombre[:-4]
    f = parche.DESTINO / nombre
    if nombre.lower().endswith('.pak') and f.is_file() and f.parent == parche.DESTINO:
        return f.read_bytes()
    return None


# El panel del launcher en dos idiomas. El elegido se recuerda mientras
# el servidor este levantado; no se guarda en configuracion.py porque es
# cosa de quien mira el panel, no del servidor.
IDIOMA_PANEL = 'es'

TEXTOS = {
    'es': {
        'titulo': 'Angels Online - Servidor Local Custom',
        'estado': 'Estado:', 'online': 'ONLINE (127.0.0.1)',
        'estacion': 'Estacion activa en el mundo (Ciudades, Lyceum y Palm Base):',
        'cambiar': 'Cambiar estacion del cliente antes de entrar:',
        'copias': 'Abrir varias copias del cliente a la vez:',
        'abiertas': 'abiertas',
        'lanzar': 'Abrir',
        'pie1': 'Flechas y bolitas infinitas activas',
        'pie2': 'Rank Promotion Medal (ID 83266) disponible (+1 Rango por uso)',
        'temporadas': ['Normal (Clasico)', 'Navidad (Nieve)', 'Halloween',
            'Sakura (Primavera)', 'Verano (Matsuri)'],
    },
    'en': {
        'titulo': 'Angels Online - Custom Local Server',
        'estado': 'Status:', 'online': 'ONLINE (127.0.0.1)',
        'estacion': 'Active season in the world (Cities, Lyceum & Palm Base):',
        'cambiar': 'Change the client season before you log in:',
        'copias': 'Open several copies of the client at once:',
        'abiertas': 'opened',
        'lanzar': 'Launch',
        'pie1': 'Infinite arrows and pellets enabled',
        'pie2': 'Rank Promotion Medal (ID 83266) available (+1 Rank per use)',
        'temporadas': ['Normal (Classic)', 'Christmas (Snow)', 'Halloween',
            'Sakura (Spring)', 'Summer (Matsuri)'],
    },
}


# Las tres pantallas del logo de arranque, una por resolucion. Viven en
# UPDATE21.PAK, que es el pak de numero mas alto que las trae.
LOGOS_ARRANQUE = ('LOGO02A', 'LOGO02B', 'LOGO02C')
PAK_LOGOS = 'UPDATE21.PAK'


def _vaciar_shp(raw: bytes) -> bytes:
    """Deja un .SHP del logo con todos sus pixeles a cero.

    El formato es 'TLHS' y la imagen va CRUDA en RGB565: en las tres
    comprueba que total - offset_de_datos == ancho * alto * 2, asi que no
    hay compresion que respetar. Se toca solo el area de pixeles y la
    cabecera se deja intacta, que es lo que hace esto seguro: el archivo
    conserva su tamano y sus medidas, y el cliente no tiene de que
    quejarse.
    """
    if raw[:4] != b'TLHS' or len(raw) < 48:
        return raw
    ancho, alto = struct.unpack_from('<II', raw, 20)
    datos = struct.unpack_from('<I', raw, 44)[0]
    if datos <= 0 or datos >= len(raw):
        return raw
    if len(raw) - datos != ancho * alto * 2:
        return raw                      # no es crudo: no se toca
    return raw[:datos] + b'\x00' * (len(raw) - datos)


def quitar_logo_arranque() -> bool:
    """Deja en blanco la pantalla del logo que sale al abrir el cliente."""
    ruta_cli = ruta_cliente()
    pak = ruta_cli / PAK_LOGOS
    if not pak.exists():
        return False
    bak = _asegurar_bak(pak)
    reemplazos = {}
    for nombre in LOGOS_ARRANQUE:
        clave = 'SHAPE' + chr(92) + 'LOGO' + chr(92) + nombre + '.SHP'
        raw = _extraer_archivo_pak(bak if bak.exists() else pak, clave)
        if raw:
            vacio = _vaciar_shp(raw)
            if vacio != raw:
                reemplazos[clave] = vacio
    if not reemplazos:
        return False
    try:
        actualizar_pak_cliente(pak, reemplazos)
        log.info('logo de arranque vaciado: %s' % ', '.join(LOGOS_ARRANQUE))
        return True
    except Exception as e:
        log.warning('no se pudo vaciar el logo: %s' % e)
        return False


# LA EXCLUSION ENTRE RAMAS DE HABILIDAD.
#
# Esta en setting/eng/skill.xml, en el atributo 互斥N ("mutuamente
# excluyente") de cada rama. Son once reglas:
#
#   Life <-> Wraith        Chaos <-> Earth
#   Meditate <-> Enhance   Grapple <-> Snipe
#   Mantle / Garment / Vestment  (las tres entre si)
#
# El servidor nunca comprobo nada: al recibir el 0x002F contenedor 10
# acepta la pareja que le manden. Quien se niega es el selector del
# cliente, y lo hace leyendo estos atributos. Quitandolos, el Skill Angel
# deja elegir cualquier rama y no hace falta el comando /rama.
#
# skill.xml vive en UPDATE8.PAK, data1.pak y update.pak, y ninguno de los
# tres lo sabe abrir nuestro lector (son del formato viejo). Por eso el
# arreglado se deja SUELTO en setting/eng/, que el cliente lee antes que
# el del pak -- lo mismo que se hace con el mapa de decoracion de la
# estacion. Para deshacerlo basta borrar ese archivo.
RUTA_SKILL_XML = 'setting/eng/skill.xml'
_RE_EXCLUSION = re.compile(r'\s*互斥\d+="[^"]*"')


def quitar_exclusion_ramas() -> int:
    """Deja skill.xml sin reglas de exclusion. Devuelve cuantas quito."""
    # La plantilla ya viene sin exclusiones y es lo unico que viaja en el
    # repo: extracted_paks no esta publicado.
    plantilla = pathlib.Path(__file__).parent / 'plantillas' / 'skill_sin_exclusion.xml.zlib'
    nuevo, cuantas = None, 0
    if plantilla.exists():
        try:
            nuevo = zlib.decompress(plantilla.read_bytes()).decode('utf-8')
            cuantas = 14
        except Exception:
            nuevo = None
    if nuevo is None:
        origen = None
        for sub in ('UPDATE8', 'update', 'data1'):
            f = RAIZ_PROYECTO / 'extracted_paks' / sub / 'setting' / 'eng' / 'skill.xml'
            if f.exists():
                origen = f
                break
        if origen is None:
            return 0
        txt = origen.read_text(encoding='utf-8-sig', errors='ignore')
        nuevo, cuantas = _RE_EXCLUSION.subn('', txt)
    if not cuantas:
        return 0
    ruta_cli = ruta_cliente()
    destino = ruta_cli / RUTA_SKILL_XML
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists() and destino.read_text(encoding='utf-8', errors='ignore') == nuevo:
            return cuantas
        destino.write_text(nuevo, encoding='utf-8')
        log.info('skill.xml suelto sin exclusiones: %d reglas quitadas' % cuantas)
    except OSError as e:
        log.warning('no se pudo escribir %s: %s' % (destino, e))
        return 0
    return cuantas


def abrir_clientes(cuantos: int = 1) -> int:
    """Lanza N copias del cliente (angel.dat o Angel.exe) y devuelve cuantas arrancaron.

    El cliente se lanza con el directorio del juego como cwd, que es de
    donde lee reg.ini para saber a que servidor conectarse. Van con un
    respiro entre una y otra: arrancandolas de golpe se pisan leyendo los
    .pak y alguna se queda a medias.
    """
    ruta_cli = ruta_cliente()
    exe = ruta_cli / 'angel.dat'
    if not exe.exists():
        exe = ruta_cli / 'Angel.exe'
    if not exe.exists():
        log.warning('no esta angel.dat ni Angel.exe en %s, no se abre nada' % ruta_cli)
        return 0
    cuantos = max(1, min(int(cuantos or 1), MAX_CLIENTES))
    abiertos = 0
    for i in range(cuantos):
        try:
            subprocess.Popen([str(exe)], cwd=str(ruta_cli), close_fds=True)
            abiertos += 1
            if i + 1 < cuantos:
                time.sleep(RESPIRO_ENTRE_CLIENTES)
        except Exception as e:
            log.warning('no se pudo abrir la copia %d: %s' % (i + 1, e))
    log.info('abiertas %d copia(s) del cliente' % abiertos)
    return abiertos


ARCHIVO_NOTICIAS = RAIZ_PROYECTO / 'data' / 'noticias.json'


def _noticias():
    """[{fecha, titulo, texto}] de data/noticias.json (lo edita el GM a mano)."""
    try:
        return json.loads(ARCHIVO_NOTICIAS.read_text(encoding='utf-8'))
    except Exception:
        return [{'fecha': '', 'titulo': 'Welcome!',
                 'texto': 'No news yet. Edit data/noticias.json on the server to add some.'}]


def pagina_noticias(pagina: str) -> str:
    """La pagina de Event News (activityurl.xml apunta aqui)."""
    import html as _h
    esc = _h.escape
    cuerpo = []
    if pagina == 'events':
        import bonos, pase, fusion
        cuerpo.append('<h2>Online Bonus</h2><ul>')
        for fid, (mins, items) in sorted(bonos.filas_online().items()):
            cuerpo.append('<li>%d min: %s</li>' % (mins, esc(', '.join(
                '%dx %s' % (n, fusion.nombre(i)) for i, n in items))))
        cuerpo.append('</ul><h2>Login Bonus (this month)</h2><ul>')
        for fid, (dias, items) in sorted(bonos.filas_login().items()):
            cuerpo.append('<li>%d days: %s</li>' % (dias, esc(', '.join(
                '%dx %s' % (n, fusion.nombre(i)) for i, n in items))))
        t = pase.temporada()
        cuerpo.append('</ul><h2>Angel Pass</h2><p>Season: <b>%s</b>, %d levels. '
                      'Complete daily and weekly quests to level up.</p>'
                      % (esc(t.get('名稱', '')), pase.nivel_max()))
    elif pagina == 'info':
        cuerpo.append('<h2>Server Info</h2><ul>'
                      '<li>Season mode: <b>%s</b></li>'
                      '<li>Open the Event Overview window for Online / Login Bonus, '
                      'Exchange shops and the Angel Pass.</li></ul>'
                      % esc(str(getattr(_cf, 'MODO_ESTACION', 'normal'))))
    else:
        cuerpo.append('<h2>%s</h2>' % ('Game News' if pagina == 'notes' else 'Server News'))
        for n in _noticias():
            cuerpo.append('<div class="n"><div class="f">%s</div><h3>%s</h3><p>%s</p></div>'
                          % (esc(str(n.get('fecha', ''))), esc(str(n.get('titulo', ''))),
                             esc(str(n.get('texto', ''))).replace('\n', '<br>')))
    menu = ''.join('<a href="/news.htm?p=%s">%s</a>' % (p, t) for t, p in BOTONES_NOTICIAS)
    return ("<html><head><meta charset='utf-8'><title>Angels Online</title><style>"
            "body{margin:0;background:#111622;color:#e6edf3;font-family:Tahoma,Arial,sans-serif;font-size:13px}"
            ".m{background:#1a2234;padding:8px 12px;border-bottom:1px solid #354463}"
            ".m a{color:#f5d76e;margin-right:14px;text-decoration:none;font-weight:bold}"
            ".c{padding:10px 16px}h2{color:#f5d76e;font-size:16px}h3{margin:2px 0}"
            ".n{background:#1a2234;border:1px solid #354463;padding:8px 10px;margin:8px 0}"
            ".f{color:#8b949e;font-size:11px}</style></head><body>"
            "<div class='m'>%s</div><div class='c'>%s</div></body></html>" % (menu, ''.join(cuerpo)))


async def _manejar_http(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    """Mini servidor HTTP para el panel embebido de START.EXE (permite cambiar modo estacional)."""
    try:
        req = await asyncio.wait_for(reader.read(2048), timeout=5.0)
        primera = req.decode('ascii', errors='ignore').splitlines()[0] if req else ''
        path = primera.split(' ')[1] if len(primera.split(' ')) > 1 else '/p.htm'
        # Si el HTTP escucha hacia fuera (VPS), a quien no es de esta maquina solo se le sirven las noticias: el panel (/p.htm) cambia la estacion y abre clientes.
        # El launcher de los jugadores abre la raiz ("http://<ip>:8280/"): es la pagina de noticias.
        peer = (writer.get_extra_info('peername') or ('',))[0]
        if peer not in ('127.0.0.1', '::1') and not path.startswith('/news.htm'):
            path = '/news.htm?p=news'

        if path.startswith('/news.htm'):
            pagina = path.split('p=', 1)[1].split('&')[0] if 'p=' in path else 'news'
            html = pagina_noticias(pagina).encode('utf-8')
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                         b"Cache-Control: no-cache\r\n"
                         + f"Content-Length: {len(html)}\r\n\r\n".encode('ascii') + html)
            await writer.drain()
            return

        if 'modo=' in path:
            nuevo_m = path.split('modo=', 1)[1].split('&')[0].strip().lower()
            if nuevo_m in MAPAS_ESTACION:
                aplicar_modo_estacion(nuevo_m)

        abiertos = 0
        if 'abrir=' in path:
            try:
                cuantos_req = int(path.split('abrir=', 1)[1]
                                              .split('&')[0].strip() or 1)
                asyncio.create_task(asyncio.to_thread(abrir_clientes, cuantos_req))
                abiertos = cuantos_req
            except ValueError:
                abiertos = 0

        global IDIOMA_PANEL
        if 'lang=' in path:
            _l = path.split('lang=', 1)[1].split('&')[0].strip().lower()
            if _l in TEXTOS:
                IDIOMA_PANEL = _l
        T = TEXTOS.get(IDIOMA_PANEL, TEXTOS['es'])

        modo_act = getattr(_cf, 'MODO_ESTACION', 'normal')
        botones = []
        etiquetas = list(zip(('normal', 'navidad', 'halloween',
                              'sakura', 'verano'), T['temporadas']))
        for k, label in etiquetas:
            activo = (k == modo_act)
            bg = '#d4af37' if activo else '#2b3448'
            fg = '#111' if activo else '#e6edf3'
            botones.append(
                f'<a href="/p.htm?modo={k}" style="display:inline-block;margin:3px 4px;padding:4px 9px;'
                f'background:{bg};color:{fg};text-decoration:none;font-weight:bold;border:1px solid #637394;'
                f'font-size:11px;">{label}</a>'
            )

        sel = []
        for cod, nom in (('es', 'ES'), ('en', 'EN')):
            act = (cod == IDIOMA_PANEL)
            sel.append(
                f'<a href="/p.htm?lang={cod}" style="display:inline-block;'
                f'margin-left:4px;padding:2px 7px;'
                f'background:{"#d4af37" if act else "#2b3448"};'
                f'color:{"#111" if act else "#e6edf3"};text-decoration:none;'
                f'font-weight:bold;border:1px solid #637394;font-size:10px;">{nom}</a>')

        html = (
            "<html><head><meta charset='utf-8'>"
            "<style>body{margin:0;padding:10px 14px;background:#111622;color:#e6edf3;"
            "font-family:Tahoma,Arial,sans-serif;font-size:12px;overflow:hidden;}"
            "h3{margin:0 0 6px 0;color:#f5d76e;font-size:14px;display:inline-block;}"
            ".box{background:#1a2234;border:1px solid #354463;padding:8px 10px;margin-top:6px;}"
            ".ok{color:#56d364;font-weight:bold;}"
            ".lang{float:right;margin-top:2px;}"
            "</style></head><body>"
            f"<span class='lang'>{''.join(sel)}</span>"
            f"<h3>{T['titulo']}</h3>"
            "<div class='box'><div style='margin-bottom:4px;color:#9fb1d1;'>"
            f"{T['copias']}</div>"
            + "".join(
                f'<a href="/p.htm?abrir={n}" style="display:inline-block;'
                f'margin:3px 3px;padding:3px 9px;background:#2b3448;color:#e6edf3;'
                f'text-decoration:none;font-weight:bold;border:1px solid #637394;'
                f'font-size:11px;">x{n}</a>' for n in (1, 2, 3, 4, 5, 8, 10))
            + f'<form action="/p.htm" method="GET" style="display:inline-block;margin:0 0 0 6px;vertical-align:middle;">'
            f'<input type="number" name="abrir" min="1" max="20" value="1" style="width:38px;background:#111622;color:#fff;border:1px solid #637394;padding:2px 4px;font-size:11px;text-align:center;">'
            f'<button type="submit" style="margin-left:4px;padding:2px 8px;background:#354463;color:#e6edf3;border:1px solid #637394;cursor:pointer;font-weight:bold;font-size:11px;">{T["lanzar"]}</button>'
            f'</form>'
            + (f"<span style='color:#56d364;margin-left:8px;font-weight:bold;'>✔ {T['abiertas']} {abiertos}</span>"
               if abiertos else "")
            + "</div>"
            "<div style='margin-top:6px;color:#8b949e;font-size:11px;'>"
            f"&bull; {T['pie1']} &nbsp;|&nbsp; &bull; {T['pie2']}"
            "</div></body></html>"
        ).encode('utf-8')

        resp = (
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: text/html; charset=utf-8\r\n"
            b"Cache-Control: no-cache\r\n"
            + f"Content-Length: {len(html)}\r\n\r\n".encode('ascii')
            + html
        )
        writer.write(resp)
        await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def iniciar_servidores_launcher():
    """Inicia los servidores FTP y HTTP locales para START.EXE."""
    p_ftp = int(getattr(_cf, 'PUERTO_UPDATE_FTP', 2121))
    p_http = int(getattr(_cf, 'PUERTO_UPDATE_HTTP', 8280))
    srvs = []
    try:
        escuchar = getattr(_cf, 'PARCHE_ESCUCHAR', '127.0.0.1') or '127.0.0.1'
        s_ftp = await asyncio.start_server(_manejar_actualizacion, escuchar, p_ftp)
        srvs.append(s_ftp)
        log.info(f"Servidor de actualizacion (FTP del START.EXE de IGG y HTTP del de Global) en {escuchar}:{p_ftp}")
    except Exception as e:
        log.warning(f"No se pudo abrir puerto FTP {p_ftp}: {e}")
    try:
        escuchar_http = getattr(_cf, 'PARCHE_ESCUCHAR', '127.0.0.1') or '127.0.0.1'
        s_http = await asyncio.start_server(_manejar_http, escuchar_http, p_http)
        srvs.append(s_http)
        log.info(f"Servidor HTTP de noticias/estacion (START.EXE) en {escuchar_http}:{p_http}")
    except Exception as e:
        log.warning(f"No se pudo abrir puerto HTTP {p_http}: {e}")
    return srvs
