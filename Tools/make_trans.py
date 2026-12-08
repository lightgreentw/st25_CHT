#!/usr/bin/env python3
"""ST25 對照檔產生器：把翻譯 CSV 轉成遊戲執行期查表用的 ST25CHT.TRS

用法:
  make_trans.py st25_dialogue_sheet.csv [更多.csv ...] -o ST25CHT.TRS [--font CFONT16.BIN] [--report 報告.txt]

CSV 欄位 (UTF-8，第一列為欄名；欄名不分大小寫)：
  english   必要。原文（要和遊戲內文字一致）
  chinese   必要。譯文；空白 = 不翻譯，遊戲照常顯示英文
  voice_id  選用。語音標籤，例如 BRID\\B_333。有填的話可以區分「同一句英文在不同場合翻不同譯文」
  source / english_bytes 等其他欄位會忽略

查表順序（遊戲內）：
  1. 語音標籤 + 英文 完全相同    ← 最精準
  2. 只有英文相同                ← 沒有語音標籤的文字（選單、物件描述）也可翻譯
  3. 只有語音標籤相同            ← 該標籤在整份表只出現一次時才會建立（容錯：英文有細微空白差異時）
  4. 電腦圖書館的視窗標題（英文以 "R: " 開頭、source 欄為 DBTITLE:...）：譯文最多 24 位元組（12 個中文字），
     建議照原格式寫成 "R: 克里斯特根星系" 或直接寫中文。
  5. 數字樣板：英文欄含 {1}、{2}…（遊戲執行時才填入的數字，例如 "...at {1}%..."）→ 只用「把數字視為佔位符」比對；
     譯文中同樣寫 {1}、{2} 即可放回對應數字。{n} 的 n = 英文裡第 n 段連續數字（從 1 起算，最多 9 段）。
  6. 前綴（source 欄寫 PREFIX:...）：遊戲把固定標題接上動態文字再顯示，例如 "Description:\n" + 存檔說明(save12)。
     english 欄寫 "Description:"（只寫第一行），譯文寫 "說明："：遊戲內「第一行等於它」的字串，第一行換成譯文、其餘照原樣接在後面。
     單獨出現 "Description:"（後面沒接文字）時也會翻。
原文含 "₂"（遊戲字型的 0x1D = 下標 2，例如 "A gas tank marked 'O₂'."；另有 0x1C = 下標 3）：english 欄照抄 "₂" (寫 "²" 也可以) 即可。
譯文裡的 "₂" / "²" 會變成遊戲的下標 2 字元 (0x1D)，"₃" / "³" 變成下標 3 (0x1C)；hook v5.5 起會把它畫成下標字。
例如譯文寫 "標示為『O₂』的氣瓶。"、"H₂O"。(Big5 本身沒有這兩個字，所以工具直接轉成遊戲用的字碼。)
譯文中的換行（儲存格內換行，或字面的 \\n 兩個字）會變成遊戲內強制換行。
遊戲視窗每列最多 24 個位元組（12 個中文字），會自動換行，不會切開中文字。
"""
import sys, csv, struct, argparse, collections, re

def H(b):
    h1, h2, h3 = 5381, 0x811C, 0x1D87
    for c in b:
        h1 = (h1 * 33 + c) & 0xFFFF
        h2 = ((h2 ^ c) * 0x1B3) & 0xFFFF
        h3 = ((((h3 << 5) | (h3 >> 11)) & 0xFFFF) + c) * 0x2F4B & 0xFFFF
    return h1, h2, h3

# 化學式自動轉下標：譯文裡的 NH3、H2O、N2O、CO2、SO2、NO2、H2S (前後不是英數字) 的 2/3 會變成下標字 (0x1D / 0x1C)。
# 遊戲字型只有下標 2 和 3 (沒有 ₄ 之類)，所以 CH4 之類不轉。要關掉請加 --no-auto-sub；也可以自己直接打 ₂ / ₃。
AUTO_SUB = re.compile(r'(?<![A-Za-z0-9])(?:NH3|H2O|N2O|CO2|SO2|NO2|H2S)(?![A-Za-z0-9])')
def auto_sub(zh):
    n = [0]
    def f(m):
        n[0] += 1
        return re.sub('[23]', lambda d: '\x1d' if d.group() == '2' else '\x1c', m.group())
    return AUTO_SUB.sub(f, zh), n[0]

def norm_en(s):
    # 遊戲字型裡 0x1D 是下標 2 (O₂、H₂、N₂)，0x1C 是下標 3；CSV 的 english 欄寫 "₂"/"²" "₃"/"³" (或字面的 \x1d)，查表時換回 0x1D / 0x1C
    s = s.replace('\u00b2', '\x1d').replace('\u2082', '\x1d').replace('\u00b3', '\x1c').replace('\u2083', '\x1c')
    return s.encode('latin-1', 'replace').replace(b'\r', b'').lstrip(b' ').rstrip(b' \n')

def b5idx(l, t):
    if l <= 0xA3: i = (l - 0xA1) * 0x9D
    elif l <= 0xC8: i = (l - 0xA4) * 0x9D + 0x198
    else: i = (l - 0xC9) * 0x9D + 0x16B1
    if t > 0x7E: t -= 0x22
    return i + t - 0x40

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv', nargs='+')
    ap.add_argument('-o', '--out', default='ST25CHT.TRS')
    ap.add_argument('--font', help='CFONT16.BIN：檢查每個中文字是否有字形')
    ap.add_argument('--report', help='把警告/統計寫入此檔')
    ap.add_argument('--no-auto-sub', action='store_true', help='不要把譯文裡的 NH3、H2O 等化學式自動轉成下標字')
    a = ap.parse_args()
    font = open(a.font, 'rb').read() if a.font else None
    log = []
    def warn(m): log.append(m); print(m)

    rows = []
    for path in a.csv:
        with open(path, encoding='utf-8-sig', newline='') as f:
            rd = csv.DictReader(f)
            cols = {c.lower().strip(): c for c in rd.fieldnames or []}
            if 'english' not in cols or 'chinese' not in cols:
                sys.exit('%s: 缺少 english / chinese 欄位 (找到: %s)' % (path, rd.fieldnames))
            for n, r in enumerate(rd, 2):
                rows.append((path, n, (r.get(cols.get('voice_id', ''), '') or '').strip(),
                             r[cols['english']] or '', (r[cols['chinese']] or ''),
                             (r.get(cols.get('source', ''), '') or '').strip()))
    print('讀入 %d 列' % len(rows))

    tagcount = collections.Counter(r[2] for r in rows if r[2])
    entries = {}            # (h2,h1) -> (keydesc, textbytes)
    en_seen = {}            # english -> (chinese bytes, where)
    ntrans = 0; bad = 0; missing_glyph = collections.Counter(); auto_count = [0]
    for path, ln, tag, en, zh, src in rows:
        if not zh.strip():
            continue
        zh = zh.replace('\\n', '\n').replace('\r\n', '\n').replace('\r', '\n').strip('\n')
        zh = zh.replace('\u00b2', '\x1d').replace('\u2082', '\x1d').replace('\u00b3', '\x1c').replace('\u2083', '\x1c')   # Big5 沒有上/下標：換成遊戲的下標字碼 0x1D(₂) / 0x1C(₃)
        if not a.no_auto_sub:
            zh, nsub = auto_sub(zh)
            auto_count[0] += nsub
        try:
            bz = zh.encode('cp950')
        except UnicodeEncodeError as e:
            bad += 1
            warn('[錯誤] %s 第%d列：無法轉成 Big5：%r' % (path, ln, zh[e.start:e.end]))
            continue
        is_prefix = src.upper().startswith('PREFIX')
        is_title = not is_prefix and (src.startswith('DBTITLE') or src.startswith('TITLE') or (en.startswith('R: ') and len(en.encode('latin-1', 'replace')) <= 24))
        if is_title and len(bz) > 24:
            bad += 1
            warn('[錯誤] %s 第%d列：標題譯文 %d 位元組，超過 24 位元組（12 個中文字）：%s' % (path, ln, len(bz), zh))
            continue
        if len(bz) > 640:
            bad += 1
            warn('[錯誤] %s 第%d列：譯文 %d 位元組，超過上限 640' % (path, ln, len(bz)))
            continue
        # 逐字檢查字形
        i = 0
        while i < len(bz):
            c = bz[i]
            if c >= 0xA1 and i + 1 < len(bz):
                t = bz[i + 1]
                if font is not None:
                    g = font[b5idx(c, t) * 30:][:30]
                    if len(g) < 30 or not any(g):
                        if bz[i:i + 2] != b'\xa1\x40':
                            missing_glyph[bz[i:i + 2].decode('cp950', 'replace')] += 1
                i += 2
            else:
                i += 1
        eb = norm_en(en)
        if not eb:
            continue
        ntrans += 1
        tb = tag.encode('latin-1')
        keys = []
        is_tpl = re.search(rb'\{[1-9]\}', eb) is not None
        if is_tpl:
            tb = b''
            nums = sorted(set(int(x) for x in re.findall(rb'\{([1-9])\}', eb)))
            if nums != list(range(1, len(nums) + 1)):
                bad += 1; warn('[錯誤] %s 第%d列：樣板佔位符必須是連續的 {1}{2}...：%s' % (path, ln, en[:40])); continue
            badph = [m for m in re.findall(rb'\{([1-9])\}', bz) if int(m) not in nums]
            if badph:
                bad += 1; warn('[錯誤] %s 第%d列：譯文用了英文沒有的佔位符 {%s}' % (path, ln, badph[0].decode())); continue
            keys.append((b'5' + re.sub(rb'\{[1-9]\}', b'\x01', eb), '5 ' + en[:30]))
            bz = re.sub(rb'\{([1-9])\}', lambda m: bytes([1, int(m.group(1))]), bz)
        elif is_prefix:
            # 前綴：遊戲把 "Description:\n" 接上動態文字(存檔說明)再顯示 → 以第一行當鍵6，其餘原文接在譯文後面；單獨出現時用鍵2
            tb = b''
            keys.append((b'6' + eb.split(b'\n')[0].rstrip(b' '), '6 ' + en[:30]))
            keys.append((b'2' + eb, '2 ' + en[:30]))
        elif is_title:
            # 電腦圖書館的視窗標題 "R: 條目名稱"：只用標題文字當鍵（遊戲內最多 24 位元組）
            tb = b''
            keys.append((b'4' + eb, '4 ' + en[:30]))
        else:
            if tb: keys.append((b'1' + tb + b'|' + eb, '1 ' + tag))
            keys.append((b'2' + eb, '2 ' + en[:30]))
            if tb and tagcount[tag] == 1: keys.append((b'3' + tb, '3 ' + tag))
        for kb, desc in keys:
            hk = H(kb)[::-1]       # 排序鍵 (h3,h2,h1)
            if hk in entries:
                if entries[hk][2] != kb:
                    bad += 1
                    warn('[錯誤] 雜湊碰撞：%s vs %s' % (entries[hk][0], desc))
                elif entries[hk][1] != bz:
                    # 有語音標籤的句子，遊戲會先用「標籤+英文」精準命中，不受「只有英文」鍵影響，所以不必提醒
                    if not (kb[:1] == b'2' and tb and entries[hk][3]):
                        warn('[注意] 相同鍵有不同譯文，採用先出現的：%s' % desc)
                continue
            entries.setdefault(hk, (desc, bz, kb, bool(tb)))
    for ch, n in missing_glyph.most_common():
        warn('[警告] 字型沒有這個字的字形：%s（%d 次）— CFONT16.BIN 會畫成空白' % (ch, n))
    if bad:
        sys.exit('有 %d 個錯誤，未產生對照檔。' % bad)
    if len(entries) > 20000:
        sys.exit('項目過多 (%d > 20000)' % len(entries))

    ks = sorted(entries)    # (h3,h2,h1)
    hdr_len = 16 + 10 * len(ks)
    blob = bytearray(); offs = {}
    for k in ks:
        bz = entries[k][1]
        if bz not in offs:
            offs[bz] = hdr_len + len(blob)
            blob += struct.pack('<H', len(bz)) + bz
    out = bytearray(b'ST25TR01' + struct.pack('<II', len(ks), 0))
    for k in ks:
        out += struct.pack('<HHHI', k[2], k[1], k[0], offs[entries[k][1]])
    out += blob
    open(a.out, 'wb').write(out)
    msg = '完成：%d 句譯文 → %d 個查表項目 → %s (%d bytes)' % (ntrans, len(ks), a.out, len(out))
    if auto_count[0]: msg += '\n其中 %d 處化學式 (NH3/H2O…) 已自動轉成下標字' % auto_count[0]
    print(msg); log.append(msg)
    if a.report: open(a.report, 'w', encoding='utf-8').write('\n'.join(log) + '\n')

main()
