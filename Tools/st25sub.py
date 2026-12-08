#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ST25 過場字幕工具：JSON 編輯檔 <-> 二進位 ST25CHT.SUB (Big5)

用法
  st25sub.py build  字幕.json [-o ST25CHT.SUB] [--voc-dir 遊戲的voc資料夾]   編譯
  st25sub.py check  字幕.json [--voc-dir ...]                                 只檢查並印出時間表
  st25sub.py dump   ST25CHT.SUB [-o 字幕.json]                                 反編譯回 JSON
  st25sub.py voc    檔案.voc ...                                              顯示 VOC 長度 (秒/時鐘/畫格)
  st25sub.py new    [-o 字幕.json]                                            產生範例 JSON (片頭 + 7 個任務標題)
  st25sub.py palette --data 遊戲資料夾 [--name BRIDGE|PALETTE|GOLD] [-o 色盤.html]   把遊戲的 256 色盤畫成色票 (含編號)

字幕字型大小 (要和 ST25CHT.CFG 的 subtitle_size、字型檔邊長一致；寬度檢查依此計算)：
  --size 19                  直接指定
  --cfg ST25CHT.CFG          從 CFG 讀 subtitle_size
  JSON 最上層 "subtitle_size": 19
  優先順序：--size > --cfg > JSON > 24。中文字寬 = 邊長，英數字寬 = 邊長 / 2 (取整)。

JSON 格式 (UTF-8)：
  {
    "voc_dir": "voc",                 可省略；end 用 "voc+2f" 時，從這裡找語音檔
    "subtitle_size": 24,              可省略；字型邊長 8~32 (也可用 --size / --cfg)
    "subs": [
      {"scene": "kirkintr",           場景代碼 (見下)
       "text":  "太空……",             字幕；\\n 換行，最多 2 行，每行最多 320 像素 (中文 = 邊長、英數 = 邊長/2)
       "start": 0.0,                  開始時間 (相對於場景啟動)
       "end":   1.2,                  結束時間
       "color": 124}                  顏色 = 遊戲調色盤的編號 0~255 (十進位或 "0x7c")。
                                      也可寫名稱 white yellow red cyan orange pink green magenta black gray，
                                      它們只是 BRIDGE/PALETTE 色盤裡的編號別名 (見 COLORS)。
                                      用 palette 子命令看每個編號實際是什麼顏色；
                                      外框顏色另由 ST25CHT.CFG 的 sub_outline 指定 (預設 125 = 黑，-1 = 不畫外框)
    ]
  }

場景代碼 (遊戲啟動語音的瞬間開始計時)：
  kirkintr        片頭開場白 (load_sfx 的名稱，不分大小寫)
  DEM0\\FLYBY      任務標題唱名：開啟 .\\voc\\DEM0\\FLYBY.voc 的瞬間 (DEM0 TUG0 LOV0 MUD0 FEA0 SIN0 VEN0)
  其他 load_sfx 名稱或 voc 路徑 (去掉 .\\voc\\ 與 .voc) 也可以用，例如 geneeulo

時間寫法 (start / end 都可以)：
  1.25  或 "1.25s"   秒
  "12f"              畫格 (1 畫格 = 3 個時鐘 = 約 0.165 秒，片頭/任務動畫的節拍)
  "20t"              BIOS 時鐘 (1/18.2065 秒，遊戲內部單位)
  end 另外可寫： "voc+2f"  = 該場景語音檔的長度 + 2 畫格 (要有 --voc-dir 或 JSON 的 voc_dir)
                 "start+3s" = 開始時間 + 3 秒
  編譯後一律存成 BIOS 時鐘 (u16)。

SUB 二進位格式 (小端)：
  "ST25SUB1" | u16 筆數 | u16 保留(0)
  每筆：u8 場景長度, 場景(大寫 ASCII), u16 開始時鐘, u16 結束時鐘, u8 顏色, u8 字數(位元組), Big5 字幕(0x0A = 換行)
"""
import sys, os, json, struct, argparse, re

TICK = 18.2065           # BIOS 時鐘 / 秒
FRAME_TICKS = 3          # 遊戲畫格 = 3 個時鐘
SCREEN_W = 320
CJK_W = 24               # 字幕字型寬 = subtitle_size (set_size 會改)
ASC_W = 12               # = subtitle_size // 2 (和 hook 的 sb_next 一致)
MAXLINES = 2
COLORS = {'white': 0x7c, 'yellow': 0x78, 'red': 0x64, 'cyan': 0x63, 'orange': 0x6e,
          'pink': 0x77, 'green': 0x60, 'magenta': 0x68, 'black': 0x7d, 'gray': 0x84}
MAGIC = b'ST25SUB1'


def voc_info(path):
    """回傳 (秒數, 取樣率)。支援類型 1/2/3/8 區塊。"""
    d = open(path, 'rb').read()
    if d[:19] != b'Creative Voice File':
        raise ValueError('不是 VOC 檔: ' + path)
    off = struct.unpack('<H', d[0x14:0x16])[0]
    t = 0.0; rate = 0.0; ext_rate = None
    while off < len(d):
        bt = d[off]
        if bt == 0:
            break
        ln = d[off + 1] | d[off + 2] << 8 | d[off + 3] << 16
        body = d[off + 4:off + 4 + ln]
        if bt == 8:
            tc, pack, mode = struct.unpack('<HBB', body[:4])
            ext_rate = 256000000.0 / ((mode + 1) * (65536 - tc))
        elif bt == 1:
            r = ext_rate if ext_rate else 1000000.0 / (256 - body[0])
            rate = r; ext_rate = None
            t += (ln - 2) / r
        elif bt == 2:
            t += ln / rate
        elif bt == 3:
            n = struct.unpack('<H', body[:2])[0] + 1
            t += n / (1000000.0 / (256 - body[2]))
        off += 4 + ln
    return t, rate


def parse_time(v, what='時間', start=None, voc=None):
    """回傳 BIOS 時鐘 (float)。"""
    if isinstance(v, (int, float)):
        return float(v) * TICK
    s = str(v).strip().lower()
    base = 0.0
    m = re.match(r'^(voc|start)\s*\+\s*(.+)$', s)
    if m:
        if m.group(1) == 'voc':
            if voc is None:
                raise ValueError('%s 用到 voc+ 但找不到語音檔 (請給 --voc-dir)' % what)
            base = voc * TICK
        else:
            if start is None:
                raise ValueError('start+ 只能用在 end')
            base = start
        s = m.group(2).strip()
    m = re.match(r'^(-?[0-9]*\.?[0-9]+)\s*(s|f|t|ms)?$', s)
    if not m:
        raise ValueError('看不懂的%s: %r' % (what, v))
    x = float(m.group(1)); u = m.group(2) or 's'
    if u == 's': x *= TICK
    elif u == 'f': x *= FRAME_TICKS
    elif u == 'ms': x = x / 1000.0 * TICK
    return base + x


def color_val(c):
    if isinstance(c, int):
        v = c
    else:
        s = str(c).strip().lower()
        if s in COLORS: v = COLORS[s]
        else:
            try: v = int(s, 0)
            except ValueError: raise ValueError('不認得的顏色: %r' % (c,))
    if not 0 <= v <= 255:
        raise ValueError('顏色要在 0~255: %r' % (c,))
    return v


def set_size(n):
    global CJK_W, ASC_W
    n = int(n)
    if not 8 <= n <= 32:
        raise ValueError('subtitle_size 要在 8~32：%r' % n)
    CJK_W = n; ASC_W = n // 2


def cfg_size(path):
    """從 ST25CHT.CFG 讀 subtitle_size (沒有則回傳 None)；格式同 hook：key=value，; # 開頭為註解，行內 ; 之後忽略"""
    val = None
    for ln in open(path, 'rb').read().decode('latin1').splitlines():
        ln = ln.strip()
        if not ln or ln[0] in ';#' or '=' not in ln: continue
        k, v = ln.split('=', 1)
        if k.strip().lower() == 'subtitle_size':
            m = re.match(r'\s*(-?\d+)', v.split(';')[0].split('#')[0])
            if m: val = int(m.group(1))
    return val


def text_width(line):
    w = 0
    for ch in line:
        w += ASC_W if ord(ch) < 0x80 else CJK_W
    return w


def scene_key(s):
    s = s.strip().replace('/', '\\').upper()
    s = re.sub(r'^\.?\\?VOC\\', '', s)
    s = re.sub(r'\.VOC$', '', s)
    return s


def find_voc(scene, voc_dir):
    if not voc_dir:
        return None
    rel = scene.replace('\\', os.sep)
    for cand in (os.path.join(voc_dir, rel + '.voc'), os.path.join(voc_dir, rel + '.VOC'),
                 os.path.join(voc_dir, 'sfx', rel + '.voc'), os.path.join(voc_dir, 'sfx', rel + '.VOC')):
        if os.path.exists(cand): return cand
    # 不分大小寫搜尋
    parts = rel.split(os.sep); cur = voc_dir
    for i, p in enumerate(parts):
        ok = None
        if os.path.isdir(cur):
            for n in os.listdir(cur):
                if n.lower() == p.lower() or (i == len(parts) - 1 and n.lower() == p.lower() + '.voc'):
                    ok = n; break
        if ok is None: return None
        cur = os.path.join(cur, ok)
    return cur if os.path.isfile(cur) else None


KNOWN_VOC = {'DEM0\\FLYBY': 0.9705}      # 已量測：使用者附的 FLYBY.VOC


def compile_subs(data, voc_dir=None, log=print, size=None):
    voc_dir = voc_dir or data.get('voc_dir')
    if size is None: size = data.get('subtitle_size')
    if size is not None: set_size(size)
    out = []; warn = 0
    for i, s in enumerate(data['subs']):
        where = '第 %d 筆' % (i + 1)
        scene = scene_key(s['scene'])
        if not re.match(r'^[A-Z0-9_\\\-\. ]{1,60}$', scene):
            raise ValueError('%s 場景代碼不合法: %r' % (where, s['scene']))
        text = s['text'].replace('\r', '')
        lines = text.split('\n')
        if len(lines) > MAXLINES:
            raise ValueError('%s 最多 %d 行' % (where, MAXLINES))
        for ln in lines:
            w = text_width(ln)
            if w > SCREEN_W:
                raise ValueError('%s 這行太寬 (%d 像素 > %d，字型邊長 %d)：%s' % (where, w, SCREEN_W, CJK_W, ln))
        try:
            bz = text.encode('cp950')
        except UnicodeEncodeError as e:
            raise ValueError('%s 有 Big5 (cp950) 沒有的字: %s' % (where, text[e.start:e.end]))
        if len(bz) > 255: raise ValueError('%s 字幕太長' % where)
        voc_len = None
        need_voc = isinstance(s['end'], str) and s['end'].strip().lower().startswith('voc')
        if need_voc:
            p = find_voc(scene, voc_dir)
            if p: voc_len = voc_info(p)[0] * 1.0
            elif scene in KNOWN_VOC: voc_len = KNOWN_VOC[scene]
            else:
                voc_len = 1.0; warn += 1
                log('警告 %s：找不到 %s.voc，語音長度暫用 1.0 秒 (請用 --voc-dir 指到遊戲的 voc 資料夾重新編譯)' % (where, scene))
        voc_ticks = voc_len * TICK if voc_len is not None else None
        st = parse_time(s['start'], '開始時間')
        if st < 0:
            log('警告 %s：開始時間為負數，改成 0 (遊戲只能在語音啟動後才開始計時)' % where); st = 0; warn += 1
        en = parse_time(s['end'], '結束時間', start=st, voc=voc_len)
        sti = int(round(st)); eni = int(round(en))
        if eni <= sti:
            raise ValueError('%s 結束時間必須大於開始時間' % where)
        if eni > 65535: raise ValueError('%s 時間太長' % where)
        out.append((scene, sti, eni, color_val(s.get('color', 'white')), bz, s['text']))
    out.sort(key=lambda r: (r[0], r[1]))
    # 同場景重疊檢查
    for a, b in zip(out, out[1:]):
        if a[0] == b[0] and b[1] < a[2]:
            log('警告 場景 %s：「%s」與「%s」時間重疊' % (a[0], a[5].replace('\n', '/'), b[5].replace('\n', '/'))); warn += 1
    blob = bytearray(MAGIC + struct.pack('<HH', len(out), 0))
    for scene, sti, eni, col, bz, txt in out:
        sc = scene.encode('ascii')
        blob += bytes([len(sc)]) + sc + struct.pack('<HHBB', sti, eni, col, len(bz)) + bz
    log('字幕字型邊長 %d (中文 %d 像素、英數 %d 像素)；ST25CHT.CFG 的 subtitle_size 與字型檔都要是 %d' % (CJK_W, CJK_W, ASC_W, CJK_W))
    return bytes(blob), out, warn


def decompile(blob):
    assert blob[:8] == MAGIC, '不是 ST25SUB1'
    n = struct.unpack('<H', blob[8:10])[0]
    p = 12; subs = []
    for _ in range(n):
        ln = blob[p]; sc = blob[p + 1:p + 1 + ln].decode('ascii'); p += 1 + ln
        st, en, col, tl = struct.unpack('<HHBB', blob[p:p + 6]); p += 6
        txt = blob[p:p + tl].decode('cp950'); p += tl
        subs.append({'scene': sc, 'text': txt, 'start': '%dt' % st, 'end': '%dt' % en, 'color': col})
    return {'subs': subs}


def timetable(out):
    cur = None
    for scene, sti, eni, col, bz, txt in out:
        if scene != cur:
            print('\n[%s]' % scene); cur = scene
        print('  %7.2fs-%7.2fs  %3d~%3d 時鐘  %4.1f~%4.1f 畫格  色%02X  %s' % (
            sti / TICK, eni / TICK, sti, eni, sti / FRAME_TICKS, eni / FRAME_TICKS, col, txt.replace('\n', ' / ')))


def read_palettes(data_dir):
    """從遊戲資料夾 (DATA.DIR/DATA.001/DATA.RUN) 取出 *.PA 色盤，回傳 {名稱: [(r,g,b)*256]} (已換算成 0~255)"""
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, '..'), here):
        if p not in sys.path: sys.path.insert(0, p)
    import st25lib
    pals = {}
    for r in st25lib.unpack_all(data_dir):
        if r[1] == 'PA' and r[2] and len(r[2]) == 768:
            p = r[2]
            pals[r[0]] = [tuple(min(255, (p[i * 3 + k] * 255 + 31) // 63) for k in range(3)) for i in range(256)]
    return pals


def palette_html(pals, names, used):
    h = ['<!doctype html><meta charset="utf-8"><title>ST25 色盤</title><style>body{font:12px sans-serif;background:#222;color:#ddd}'
         'table{border-collapse:collapse;margin:8px 0 24px}td{width:44px;height:44px;text-align:center;border:1px solid #000;'
         'vertical-align:bottom;font-size:11px;text-shadow:0 0 2px #000,0 0 2px #000;color:#fff}'
         '.u{outline:3px solid #f0f;outline-offset:-3px}</style><h2>ST25 遊戲色盤 (格內 = 十進位編號 / 十六進位)</h2>'
         '<p>洋紅框 = 目前字幕 JSON 用到的編號。CFG/JSON 的 color 就填這個編號。'
         'BRIDGE/PALETTE 是艦橋與多數場景；GOLD 是金色標誌畫面，兩者編號對應的顏色不同。'
         '片頭與任務場景實際使用哪一張，請用 diag=1 的 CJKLOG.TXT 檢查 (U+ 行會印出實際 RGB)。</p>']
    for nm in names:
        h.append('<h3>%s</h3><table>' % nm)
        for r in range(16):
            h.append('<tr>')
            for c in range(16):
                i = r * 16 + c; R, G, B = pals[nm][i]
                h.append('<td class="%s" style="background:rgb(%d,%d,%d)" title="%d (0x%02X) rgb(%d,%d,%d)">%d<br>%02X</td>' % ('u' if i in used else '', R, G, B, i, i, R, G, B, i, i))
            h.append('</tr>')
        h.append('</table>')
    return '\n'.join(h)


SAMPLE = {
    "voc_dir": "voc",
    "subs": [
        {"scene": "kirkintr", "text": "太空……", "start": 0.0, "end": 1.2, "color": "white"},
        {"scene": "kirkintr", "text": "最後的開拓邊疆。", "start": 1.35, "end": 3.2, "color": "white"},
        {"scene": "kirkintr", "text": "這是星艦企業號\n的太空航程。", "start": 3.6, "end": 6.7, "color": "white"},
        {"scene": "kirkintr", "text": "它的五年任務：", "start": 6.75, "end": 8.1, "color": "white"},
        {"scene": "kirkintr", "text": "探索未知的新世界，", "start": 8.3, "end": 10.6, "color": "white"},
        {"scene": "kirkintr", "text": "尋找新的生命與新文明，", "start": 10.75, "end": 13.8, "color": "white"},
        {"scene": "kirkintr", "text": "勇敢航向\n前人未至之處。", "start": 14.35, "end": 18.2, "color": "white"},
    ] + [
        {"scene": sc + "\\FLYBY", "text": zh, "start": 0, "end": "voc+2f", "color": "yellow"}
        for sc, zh in (("DEM0", "惡魔世界"), ("TUG0", "劫持"), ("LOV0", "愛的勞役遭危"),
                       ("MUD0", "又一場混亂"), ("FEA0", "羽蛇神"), ("SIN0", "那輪老惡魔之月"), ("VEN0", "復仇"))
    ]
}


def main():
    ap = argparse.ArgumentParser(description='ST25 過場字幕工具')
    sp = ap.add_subparsers(dest='cmd', required=True)
    for c in ('build', 'check'):
        p = sp.add_parser(c); p.add_argument('json'); p.add_argument('-o', '--out', default='ST25CHT.SUB'); p.add_argument('--voc-dir')
        p.add_argument('--size', type=int, help='字幕字型邊長 8~32 (預設 24)'); p.add_argument('--cfg', help='從 ST25CHT.CFG 讀 subtitle_size')
    p = sp.add_parser('dump'); p.add_argument('sub'); p.add_argument('-o', '--out')
    p = sp.add_parser('voc'); p.add_argument('files', nargs='+')
    p = sp.add_parser('new'); p.add_argument('-o', '--out', default='ST25CHT_SUB.json')
    p = sp.add_parser('palette'); p.add_argument('--data', required=True, help='遊戲資料夾 (有 DATA.DIR / DATA.001 / DATA.RUN)')
    p.add_argument('--name', action='append', help='色盤名稱 (可重複)；預設 BRIDGE PALETTE GOLD'); p.add_argument('-o', '--out', default='ST25_palette.html')
    p.add_argument('--json', help='標出這份字幕 JSON 用到的編號'); p.add_argument('--list', action='store_true', help='另外在終端機印出編號/RGB')
    a = ap.parse_args()
    if a.cmd in ('build', 'check'):
        data = json.load(open(a.json, encoding='utf-8-sig'))
        size = a.size
        if size is None and a.cfg:
            size = cfg_size(a.cfg)
            if size is None: print('警告：%s 裡沒有 subtitle_size，改用 JSON/預設' % a.cfg)
        blob, out, warn = compile_subs(data, a.voc_dir, size=size)
        timetable(out)
        if a.cmd == 'build':
            open(a.out, 'wb').write(blob)
            print('\n已寫出 %s：%d 筆，%d 位元組，警告 %d' % (a.out, len(out), len(blob), warn))
        else:
            print('\n檢查完成：%d 筆，警告 %d' % (len(out), warn))
    elif a.cmd == 'dump':
        data = decompile(open(a.sub, 'rb').read())
        s = json.dumps(data, ensure_ascii=False, indent=2)
        if a.out: open(a.out, 'w', encoding='utf-8').write(s)
        else: print(s)
    elif a.cmd == 'voc':
        for f in a.files:
            t, r = voc_info(f)
            print('%s: %.3f 秒 = %.1f 時鐘 = %.1f 畫格  (取樣率 %.0f Hz)' % (f, t, t * TICK, t * TICK / FRAME_TICKS, r))
    elif a.cmd == 'palette':
        pals = read_palettes(a.data)
        names = [n.upper() for n in (a.name or ['BRIDGE', 'PALETTE', 'GOLD'])]
        for n in names:
            if n not in pals: raise SystemExit('找不到色盤 %s；可用：%s' % (n, ' '.join(sorted(pals))))
        used = set()
        if a.json:
            used = {color_val(x.get('color', 'white')) for x in json.load(open(a.json, encoding='utf-8-sig'))['subs']}
        open(a.out, 'w', encoding='utf-8').write(palette_html(pals, names, used))
        print('已寫出', a.out, '(用瀏覽器開啟)')
        if a.list:
            for n in names:
                print('[%s]' % n)
                for i in range(256): print('  %3d 0x%02X  rgb(%3d,%3d,%3d)' % ((i, i) + pals[n][i]))
    elif a.cmd == 'new':
        json.dump(SAMPLE, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        print('已寫出', a.out)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as e:
        sys.exit('錯誤：%s' % (e.args[0] if isinstance(e, KeyError) else e))
