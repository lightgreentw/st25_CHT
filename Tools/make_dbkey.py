#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ST25CHT 電腦圖書館：產生中文版 DB.KEY 與 FILEnnn.DB 內文 (v6.3，原版資料一律從「使用者自己的遊戲資料夾」讀取)

本工具與發布用的翻譯檔 (st25_library_zh.csv) 都「不含任何遊戲原始內容」；英文標題、DB.KEY 的關鍵字、語音標籤都在執行時
從你自己的 DATA.DIR / DATA.RUN / DATA.001 讀出來，產生的 patches\\ 檔案只存在你的電腦上，不要再散布。
需要同資料夾的 st25res.py、st25lz.py。

【三種用法】
1) 產生 patches (一般使用者)：
     python make_dbkey.py -g 遊戲資料夾 -z st25_library_zh.csv -o out_dbkey
   → out_dbkey\\patches\\DB.KEY、patches\\FILEnnn.DB (只輸出有填中文內文的項目)，整個 patches 資料夾放進遊戲資料夾。
     out_dbkey\\text\\ 與 out_dbkey\\DB.KEY 是同內容的純文字 Big5 版，方便檢查。
2) 翻譯者：從自己的遊戲匯出「工作表」 (含英文，只供自己翻譯用，不要發布)：
     python make_dbkey.py -g 遊戲資料夾 --export-sheet st25_library_work.csv
   工作表欄位：resource, voice_id, title_en, title_zh, body_en, body_zh, check；填 title_zh / body_zh 後可以直接當 -z 使用。
3) 發布：把工作表 (或舊版 st25_library_sheet.csv，用 -s 讀) 轉成「只有中文」的發布檔：
     python make_dbkey.py -g 遊戲資料夾 -z st25_library_work.csv --export-zh st25_library_zh.csv
     python make_dbkey.py -g 遊戲資料夾 -s st25_library_sheet.csv --export-zh st25_library_zh.csv
   發布檔欄位：resource, title_zh, body_zh, check。check = 原版標題與內文前 50 字的 CRC32 (不是原文)，用來偵測遊戲版本不同。

【翻譯檔格式】 resource = FILE000.DB ~ FILE181.DB、DB1.DB ~ DB3.DB、FILE035.TXT (共 186 個資源)。
  title_zh：中文標題。DB.KEY 清單顯示 (最多 36 位元組 = 18 字，必須以中文字開頭)；FILEnnn.DB 的視窗標題 (最多 21 位元組，超過自動截短並提醒)。
  body_zh ：中文內文。一個換行 = 一個段落；不用自己斷行 (工具切成每行 <= 74 位元組，不切斷雙位元組字)；不能含 "$"、不能以 "#" 開頭；必須能轉 Big5。
  兩欄都可以留空：title_zh 空 = 清單只顯示英文；body_zh 空 = 該資源不產生檔案 (沿用原版英文)。
  語音標籤 (#COMP\\COMPUnnn#) 由工具從原版資源補回，原版有語音的條目照樣有語音。

DB.KEY 每行：fileNNN <中文標題> <英文標題> | <原版全部關鍵字>
  ST25CHT.EXE 的清單顯示「中文標題 英文標題」(到 | 為止)，點選後直接開啟該筆；| 後面保留原版關鍵字，所以用原版 EXE 時打英文關鍵字仍有效。
選項：-f 0,34,100-110,DB2,T35 只輸出指定內文；--no-body 只做 DB.KEY。
"""
import csv, os, sys, argparse, collections, re, zlib

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
EN_MAX, ZH_MAX = 40, 36
ZH_TITLE_MAX = 21          # 遊戲視窗標題 "R: " + 標題，標題最多 21 位元組
LINE_MAX = 74              # 內文每行最多位元組 (原版約 78)
RES_NAMES = ['DB1.DB', 'DB2.DB', 'DB3.DB'] + ['FILE%03d.DB' % n for n in range(182)] + ['FILE035.TXT']


# ---------------------------------------------------------------- 讀原版 (使用者自己的遊戲資料夾)
def load_game(gd):
    """→ (DB.KEY bytes, {資源名: bytes})；資源名 = RES_NAMES 之一"""
    try:
        import st25res
    except ImportError:
        sys.exit('找不到 st25res.py / st25lz.py (請放在同一個資料夾)')
    for f in ('DATA.DIR', 'DATA.RUN', 'DATA.001'):
        if st25res.ci(gd, f) is None:
            sys.exit('在 %s 找不到 %s (請用 -g 指定遊戲資料夾)' % (gd, f))
    ents, D = st25res.entries(gd)
    want = set(RES_NAMES) | {'DB.KEY'}
    got = {}
    for nm, ty, pos, dl in ents:
        full = '%s.%s' % (nm, ty)
        if full in want and full not in got:
            got[full] = st25res.get(D, pos, dl)
    miss = [n for n in RES_NAMES + ['DB.KEY'] if n not in got]
    if miss:
        sys.exit('遊戲資料裡找不到：%s (不是 Star Trek 25th Anniversary 的 DATA？)' % ' '.join(miss[:5]))
    return got['DB.KEY'], {n: got[n] for n in RES_NAMES}


def parse_orig(data):
    """原版 FILEnnn.DB → (標題, 語音標籤或 '', 內文 bytes)"""
    t, _, rest = data.partition(b'\r\n')
    voice = ''
    m = re.match(rb'#([^#\r\n]*)#', rest)
    if m:
        voice = m.group(1).decode('latin-1'); rest = rest[m.end():]
        if rest.startswith(b'\r\n'): rest = rest[2:]
    rest = rest.split(b'$', 1)[0]
    return t.decode('latin-1').strip(), voice, rest


def loader_text(b):
    """模擬遊戲載入器：後面不是 CR 的 CRLF → CR CR；顯示時忽略 CR → 硬斷行接起來，空行 = 一個換行"""
    b = bytearray(b)
    for p in range(len(b) - 1):
        if b[p] == 0x0d and b[p + 1] == 0x0a and (p + 2 >= len(b) or b[p + 2] != 0x0d):
            b[p + 1] = 0x0d
    return bytes(b).replace(b'\r', b'').decode('latin-1').strip()


def keyof(text):
    """英文內文的比對鍵：只留可見 ASCII (去掉所有空白)，前 50 字"""
    return re.sub(r'[^\x21-\x7e]', '', text)[:50]


def check_of(title, text):
    return '%08X' % (zlib.crc32((title.strip() + '|' + keyof(text)).encode('latin-1', 'replace')) & 0xffffffff)


class Orig:
    def __init__(self, gd):
        self.key, raw = load_game(gd)
        self.info = {}
        for n in RES_NAMES:
            t, v, body = parse_orig(raw[n])
            txt = loader_text(body)
            self.info[n] = dict(title=t, voice=v, text=txt, check=check_of(t[:21].rstrip(), txt))
        self.by = collections.defaultdict(list)
        for n in RES_NAMES:
            self.by[(self.info[n]['title'][:21].rstrip(), keyof(self.info[n]['text']))].append(n)
        self.by_title = collections.defaultdict(list)
        for n in RES_NAMES:
            self.by_title[self.info[n]['title'][:21].rstrip()].append(n)


# ---------------------------------------------------------------- 翻譯檔
def clean_zh(c):
    c = (c or '').replace('\r\n', '\n').replace('\r', '\n').strip()
    if c.startswith('R:') or c.startswith('R：'):
        c = c[2:].strip()
    return c


def load_zh(path, orig, errs, warns):
    """-z 檔 (發布檔或工作表) → {資源名: (title_zh, body_zh)}"""
    out = {}
    for i, r in enumerate(csv.DictReader(open(path, encoding='utf-8-sig')), 2):
        name = (r.get('resource') or '').strip().upper()
        if not name:
            continue
        if name not in orig.info:
            errs.append('%s 第 %d 列：未知的資源名 %s' % (os.path.basename(path), i, name)); continue
        t, b = clean_zh(r.get('title_zh')), clean_zh(r.get('body_zh'))
        if not t and not b:
            continue
        chk = (r.get('check') or '').strip().upper()
        if chk and chk != orig.info[name]['check']:
            warns.append('%s：check 不符 (你的遊戲資料和翻譯檔對應的版本不同？)，仍照常處理' % name)
        out[name] = (t, b)
    return out


def load_old_sheet(path, orig, errs, warns):
    """舊版對照表 (source=DBTITLE:xxx / DB:xxx，english/chinese 欄) → {資源名: (title_zh, body_zh)}；以遊戲原版的 (標題, 內文前 50 字) 對應"""
    rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
    out = {}; seen = set(); i = 0
    while i + 1 < len(rows):
        a, b = rows[i], rows[i + 1]
        if not (a['source'].startswith('DBTITLE:') and b['source'].startswith('DB:') and a['source'][8:] == b['source'][3:]):
            i += 1; continue
        i += 2
        te = a['english'].strip()
        te = te[2:].strip() if te.startswith('R:') else te
        cand = orig.by.get((te, keyof(re.sub(r'\s+', ' ', b['english']))), [])
        if not cand:
            cand = orig.by_title.get(te, [])
        cand = [c for c in cand if c not in out and c not in seen]
        t, bd = clean_zh(a['chinese']), clean_zh(b['chinese'])
        if not t and not bd:
            if cand: seen.add(cand[0])
            continue
        if not cand:
            errs.append('對照表「%s」(%s) 在你的遊戲裡找不到對應資源 (英文被改過 / 遊戲版本不同？)' % (te, a['source'][8:])); continue
        seen.add(cand[0]); out[cand[0]] = (t, bd)
    return out



# ---------------------------------------------------------------- 產生 DB.KEY
def build_key(orig, zhmap, errs):
    out = []; ntr = 0
    for raw in orig.key.split(b'\n'):
        line = raw.rstrip(b'\r')
        if line.startswith(b'$') or line.startswith(b'\x1a'):
            break
        if not line.startswith(b'file'):
            continue
        name = line[:7].decode('latin-1'); n = int(name[4:])
        keys = line[8:].decode('latin-1').strip()
        res = 'FILE%03d.DB' % n
        en = orig.info[res]['title'] if res in orig.info else ''
        c = zhmap.get(res, ('', ''))[0]
        try:
            bz = c.encode('cp950')
        except UnicodeEncodeError as e:
            errs.append('%s 標題無法轉 Big5：%r' % (res, c[e.start:e.end])); bz = b''
        if bz and bz[0] < 0x80:
            errs.append('%s 中文標題必須以中文字開頭：%s' % (res, c)); bz = b''
        if len(bz) > ZH_MAX:
            errs.append('%s 中文標題 %d 位元組，超過 %d：%s' % (res, len(bz), ZH_MAX, c)); bz = b''
        if bz:
            ntr += 1
        parts = [name.encode('latin-1')]
        if bz:
            parts.append(bz)
        if en:
            parts += [en[:EN_MAX].encode('latin-1', 'replace'), b'|']
        if keys:
            parts.append(keys.encode('latin-1'))
        out.append(b' '.join(parts))
    return b'\r\n'.join(out) + b'\r\n$\r\n\x1a', ntr


# ---------------------------------------------------------------- 產生 FILEnnn.DB 內文
def wrap_big5(par, width=LINE_MAX):
    """Big5 位元組串 → 每行 <= width 位元組的行 (不切斷雙位元組字)"""
    lines = []; i = 0; n = len(par)
    while i < n:
        j = i
        while j < n:
            step = 2 if (par[j] >= 0x81 and j + 1 < n) else 1
            if j + step - i > width:
                break
            j += step
        lines.append(par[i:j]); i = j
    return lines or [b'']


def title_big5(t, name, warns):
    bz = t.encode('cp950')
    if len(bz) <= ZH_TITLE_MAX:
        return bz
    k = 0
    while k < len(bz):
        step = 2 if bz[k] >= 0x81 and k + 1 < len(bz) else 1
        if k + step > ZH_TITLE_MAX:
            break
        k += step
    warns.append('%s 標題 %d 位元組，超過 %d，視窗標題已截成 "%s"' % (name, len(bz), ZH_TITLE_MAX, bz[:k].decode('cp950')))
    return bz[:k]


def build_body(title_zh, title_en, voice, zh, name, errs, warns):
    """→ 該資源的內容 bytes (Big5、CRLF)，出錯回 None"""
    try:
        body = zh.encode('cp950')
    except UnicodeEncodeError as e:
        errs.append('%s 內文有無法轉 Big5 的字：%r' % (name, zh[e.start:e.end])); return None
    if b'$' in body or b'\x1a' in body or b'\0' in body:
        errs.append('%s 內文不能含 "$" (它是資料結尾記號)，請改用全形 ＄ 或換個寫法' % name); return None
    if body.startswith(b'#'):
        errs.append('%s 內文不能以 "#" 開頭 (會被當成語音標籤)' % name); return None
    try:
        t = title_big5(title_zh, name, warns) if title_zh else title_en.encode('latin-1', 'replace')
    except UnicodeEncodeError as e:
        errs.append('%s 標題有無法轉 Big5 的字：%r' % (name, title_zh[e.start:e.end])); return None
    out = [t + b'\r\n']
    if voice:
        out.append(b'#' + voice.encode('latin-1') + b'#\r\n')
    for k, par in enumerate(body.split(b'\n')):
        if k:
            out.append(b'\r\n')                 # 段落間多一個 CRLF → 載入後剩一個換行
        for ln in (wrap_big5(par) if par else []):   # 空段落 (連續兩個換行) 只留下段落間的 CRLF
            out.append(ln + b'\r\n')
    out.append(b'$\r\n')
    return b''.join(out)


def parse_files(s):
    """'0,34,100-110,DB2,T35' → 集合 (FILE000.DB / DB2.DB / FILE035.TXT)"""
    sel = set()
    for tok in s.split(','):
        tok = tok.strip().upper()
        if not tok: continue
        if tok.startswith('DB'): sel.add(tok if tok.endswith('.DB') else tok + '.DB')
        elif tok.startswith('T'): sel.add('FILE%03d.TXT' % int(tok[1:]))
        elif '-' in tok:
            a, b = tok.split('-'); sel.update('FILE%03d.DB' % n for n in range(int(a), int(b) + 1))
        else: sel.add('FILE%03d.DB' % int(tok))
    return sel


def build_bodies(orig, zhmap, only, errs, warns):
    out = {}
    for name in RES_NAMES:
        if name not in zhmap or not zhmap[name][1]:
            continue
        if only and name not in only:
            continue
        i = orig.info[name]
        d = build_body(zhmap[name][0], i['title'], i['voice'], zhmap[name][1], name, errs, warns)
        if d is not None:
            out[name] = d
    return out


# ---------------------------------------------------------------- 匯出
def export_sheet(orig, path, zhmap=None):
    zhmap = zhmap or {}
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['resource', 'voice_id', 'title_en', 'title_zh', 'body_en', 'body_zh', 'check'])
        for n in RES_NAMES:
            i = orig.info[n]; z = zhmap.get(n, ('', ''))
            w.writerow([n, i['voice'], i['title'], z[0], i['text'], z[1], i['check']])


def export_zh(orig, zhmap, path):
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['resource', 'title_zh', 'body_zh', 'check'])
        for n in RES_NAMES:
            if n in zhmap and (zhmap[n][0] or zhmap[n][1]):
                w.writerow([n, zhmap[n][0], zhmap[n][1], orig.info[n]['check']])


def generate(game, zh=None, sheet=None, only=None, log=print):
    """給 st25cht_build 呼叫：回傳 ({'DB.KEY': patch bytes, 'FILE001.DB': patch bytes, ...}, 統計字串)。出錯會 raise RuntimeError。"""
    import st25lz
    orig = Orig(game)
    errs = []; warns = []
    zhmap = {}
    if zh: zhmap.update(load_zh(zh, orig, errs, warns))
    if sheet:
        for k, v in load_old_sheet(sheet, orig, errs, warns).items(): zhmap.setdefault(k, v)
    data, ntr = build_key(orig, zhmap, errs)
    bodies = build_bodies(orig, zhmap, only, errs, warns)
    for w in warns: log('  [提醒] ' + w)
    if errs:
        raise RuntimeError('翻譯檔有錯誤：\n  ' + '\n  '.join(errs[:20]))
    out = {'DB.KEY': st25lz.make_patch(data)}
    for name, d in bodies.items(): out[name] = st25lz.make_patch(d)
    return out, 'DB.KEY %d 行 (已翻譯標題 %d)，內文 %d 個資源' % (data.count(b'\nfile') + 1, ntr, len(bodies))


def main():
    ap = argparse.ArgumentParser(description='ST25CHT 中文 DB.KEY / FILEnnn.DB 產生工具 (v6.3)')
    ap.add_argument('-g', '--game', required=True, help='你的遊戲資料夾 (有 DATA.DIR / DATA.RUN / DATA.001)')
    ap.add_argument('-z', '--zh', help='翻譯檔 st25_library_zh.csv (或工作表)')
    ap.add_argument('-s', '--sheet', help='舊版對照表 st25_library_sheet.csv (DBTITLE/DB 列)')
    ap.add_argument('-o', '--out', default='out_dbkey')
    ap.add_argument('-f', '--files', default='', help='只輸出這些內文：0,34,100-110,DB2,T35')
    ap.add_argument('--no-body', action='store_true', help='只做 DB.KEY，不輸出 FILEnnn.DB')
    ap.add_argument('--export-sheet', metavar='CSV', help='從遊戲匯出翻譯工作表 (含英文，僅供自用)')
    ap.add_argument('--export-zh', metavar='CSV', help='把 -z / -s 轉成只有中文的發布檔')
    a = ap.parse_args()
    orig = Orig(a.game)
    errs = []; warns = []
    zhmap = {}
    if a.zh:
        zhmap.update(load_zh(a.zh, orig, errs, warns))
    if a.sheet:
        for k, v in load_old_sheet(a.sheet, orig, errs, warns).items():
            zhmap.setdefault(k, v)
    for w in warns: print('[提醒]', w)
    nw = len(warns)
    if a.export_sheet:
        export_sheet(orig, a.export_sheet, zhmap)
        print('工作表 (含英文，僅供自用，不要發布)：%s' % a.export_sheet)
        if not (a.zh or a.sheet) and not a.export_zh:
            return
    if a.export_zh:
        for e in errs: print('[錯誤]', e)
        if errs: sys.exit(1)
        export_zh(orig, zhmap, a.export_zh)
        print('發布檔 (只有中文)：%s，%d 個資源有翻譯' % (a.export_zh, sum(1 for v in zhmap.values() if v[0] or v[1])))
        return
    if not (a.zh or a.sheet):
        ap.error('請用 -z 指定翻譯檔 (或 --export-sheet 先匯出工作表)')
    data, ntr = build_key(orig, zhmap, errs)
    bodies = {} if a.no_body else build_bodies(orig, zhmap, parse_files(a.files) if a.files else None, errs, warns)
    for w in warns[nw:]: print('[提醒]', w)
    for e in errs: print('[錯誤]', e)
    if errs:
        sys.exit(1)
    import st25lz
    os.makedirs(os.path.join(a.out, 'patches'), exist_ok=True)
    os.makedirs(os.path.join(a.out, 'text'), exist_ok=True)
    open(os.path.join(a.out, 'DB.KEY'), 'wb').write(data)
    pk = st25lz.make_patch(data)
    open(os.path.join(a.out, 'patches', 'DB.KEY'), 'wb').write(pk)
    print('%s：DB.KEY %d 行 (已翻譯標題 %d)，純文字 %d 位元組，patches\\DB.KEY %d 位元組' % (a.out, data.count(b'\nfile') + 1, ntr, len(data), len(pk)))
    tot = 0
    for name, d in sorted(bodies.items()):
        open(os.path.join(a.out, 'text', name), 'wb').write(d)
        p = st25lz.make_patch(d)
        open(os.path.join(a.out, 'patches', name), 'wb').write(p); tot += len(p)
    if not a.no_body:
        print('內文：%d 個資源 (%s)，patches 共 %d 位元組' % (len(bodies), ' '.join(sorted(bodies)[:8]) + (' ...' if len(bodies) > 8 else ''), tot))


if __name__ == '__main__':
    main()
