#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""st25bm — ST25CHT 外部點陣圖 (.BM) 轉檔工具  (v5.7)

把 256 色 PCX 轉成遊戲內部的 BM 資源格式，用遊戲自己的色盤 (PALETTE/PA)，
放進遊戲資料夾的 ST25BM\\ 底下，ST25CHT.EXE 執行時會用它取代 DATA.001 裡同名的圖。

  st25bm.py pcx2bm  VENG9.pcx TURBO1.pcx ... [-o ST25BM]   PCX -> BM (檔名取自主檔名：TURBO1.pcx -> TURBO1.BM)
  st25bm.py pcx2bm  TURBO1.pcx ... --patches-only -o patches   PCX -> patches\\TURBO1.BMP (遊戲引擎內建的取代機制)
  st25bm.py bm2patch ST25BM\\*.BM -o patches                   已有的 .BM -> patches\\*.BMP
  st25bm.py bm2pcx  ST25BM\\TURBO1.BM [-o 輸出資料夾]          BM -> PCX (用遊戲色盤；可拿來檢查/再編輯)
  st25bm.py info    ST25BM\\*.BM                               顯示尺寸/用色
  st25bm.py palette [-o GAME.PAL | game_palette.pcx]          輸出遊戲色盤 (Photoshop/GIMP .act 風格 768 位元組 RGB8，或 16x16 色票 PCX)

BM 格式 (遊戲的 "bmp" 類資源)：4 個 0 位元組 + 寬(word) + 高(word) + 寬*高 個色盤索引 (列優先、無壓縮)。
"""
import sys, os, struct, argparse, glob, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import st25lz                                       # 與遊戲資源相同的 LZ 壓縮 (patches\\ 檔案需要)

GAME_PAL6 = None                                   # 256 * (R,G,B) 各 0..63 (VGA 6 bit)：執行時從「你的遊戲資料夾」的 PALETTE.PAL 讀入 (本工具不內建)
PAL = None
_exact = {}

def init_palette(raw):
    global GAME_PAL6, PAL, _exact
    GAME_PAL6 = bytes(raw[:768])
    PAL = [tuple(GAME_PAL6[i * 3:i * 3 + 3]) for i in range(256)]
    _exact = {}
    for i, c in enumerate(PAL): _exact.setdefault(c, []).append(i)

def load_game_palette(gd):
    import st25res
    ents, D = st25res.entries(gd)
    for n, t, p, l in ents:
        if (n, t) == ('PALETTE', 'PAL'):
            init_palette(st25res.get(D, p, l)); return
    die('在 %s 找不到 PALETTE.PAL 資源 (請用 -g 指定遊戲資料夾)' % gd)

# 與原版遊戲圖一致的「偏好索引」：同一個 RGB 在色盤裡有好幾個索引時，採用原版 VENG9/TURBOn 最常用的那個
PREF = {(0, 0, 0): 125, (0, 5, 0): 143, (0, 6, 9): 206, (0, 8, 0): 142, (0, 9, 12): 205, (0, 12, 0): 141, (0, 15, 0): 5, (0, 15, 31): 7, (0, 19, 0): 190, (0, 24, 0): 189, (0, 28, 0): 188, (0, 47, 0): 184, (1, 11, 15): 204, (2, 14, 18): 203, (3, 3, 3): 126, (4, 0, 0): 159, (4, 17, 21): 202, (6, 20, 24): 201, (7, 0, 0): 158, (8, 24, 27): 200, (10, 0, 0): 157, (11, 27, 30): 199, (13, 0, 0): 156, (14, 31, 33): 198, (15, 15, 0): 30, (15, 31, 31): 37, (16, 0, 0): 155, (17, 34, 36): 197, (19, 2, 0): 154, (20, 7, 0): 183, (21, 0, 0): 166, (21, 37, 39): 196, (23, 4, 1): 153, (24, 41, 42): 195, (26, 5, 1): 152, (28, 44, 45): 194, (30, 8, 2): 151, (31, 0, 0): 50, (31, 47, 47): 68, (33, 47, 48): 193, (35, 0, 0): 211, (35, 11, 4): 150, (38, 0, 0): 164, (38, 20, 0): 180, (38, 51, 51): 192, (40, 14, 8): 149, (42, 0, 0): 212, (44, 0, 0): 210, (44, 26, 0): 179, (46, 0, 0): 163, (47, 18, 14): 148, (47, 47, 0): 90, (49, 0, 0): 213, (50, 32, 0): 178, (50, 50, 50): 137, (53, 0, 0): 209, (54, 54, 54): 138, (55, 24, 21): 147, (56, 0, 0): 214, (56, 39, 0): 177, (58, 58, 58): 139, (63, 0, 0): 215, (63, 31, 31): 146, (63, 40, 40): 145, (63, 47, 0): 176, (63, 49, 49): 144, (63, 63, 63): 140}
SIZES = {'VENG9': (320, 200), 'VENG9B': (320, 200)}      # 已知尺寸
ANIM = range(208, 216)                              # 疑似色盤循環區 (原版紅色漸層)

def die(m):
    sys.stderr.write('錯誤: %s\n' % m); sys.exit(1)

# ------------------------------------------------------------------ PCX
def read_pcx(fn):
    d = open(fn, 'rb').read()
    if len(d) < 129 or d[0] != 10: die('%s 不是 PCX 檔' % fn)
    if d[2] != 1: die('%s: 只支援 RLE 壓縮的 PCX' % fn)
    if d[3] != 8 or d[65] != 1: die('%s: 必須是 8 bit、單一色版 (256 色索引) 的 PCX；目前 bpp=%d planes=%d' % (fn, d[3], d[65]))
    w = (d[8] | d[9] << 8) - (d[4] | d[5] << 8) + 1
    h = (d[10] | d[11] << 8) - (d[6] | d[7] << 8) + 1
    bpl = d[66] | d[67] << 8
    if len(d) < 769 or d[-769] != 12: die('%s: 找不到檔尾的 256 色色盤 (0x0C)' % fn)
    pal = [tuple(d[-768 + i * 3:-768 + i * 3 + 3]) for i in range(256)]
    pos, rows = 128, []
    for _ in range(h):
        row = bytearray()
        while len(row) < bpl:
            if pos >= len(d) - 769: die('%s: 影像資料不足' % fn)
            b = d[pos]; pos += 1
            if b >= 0xC0:
                n = b & 0x3F; row += bytes([d[pos]]) * n; pos += 1
            else:
                row.append(b)
        rows.append(bytes(row[:w]))
    return w, h, rows, pal

def write_pcx(fn, w, h, rows, pal8):
    out = bytearray(128)
    out[0] = 10; out[1] = 5; out[2] = 1; out[3] = 8
    struct.pack_into('<4H', out, 4, 0, 0, w - 1, h - 1)
    struct.pack_into('<2H', out, 12, 72, 72)
    out[65] = 1
    bpl = w + (w & 1)
    struct.pack_into('<HH', out, 66, bpl, 1)
    for r in rows:
        r = bytes(r) + b'\0' * (bpl - w)
        i = 0
        while i < bpl:
            v = r[i]; n = 1
            while i + n < bpl and r[i + n] == v and n < 63: n += 1
            if n > 1 or v >= 0xC0: out.append(0xC0 | n)
            out.append(v); i += n
    out.append(12)
    for c in pal8: out += bytes(c)
    open(fn, 'wb').write(out)

def to6(c):           # 8 bit -> 6 bit (四捨五入；VGA 色盤放大成 8 bit 的常見做法都會回到原值)
    return tuple(min(63, (v + 2) >> 2) for v in c)
def to8(c):
    return tuple(min(255, v * 4 + (v >> 4)) for v in c) if False else tuple(v * 4 for v in c)
def game_pal8():
    return [tuple(v * 4 for v in c) for c in PAL]

# ------------------------------------------------------------------ 索引對應

def pick_index(c6):
    """RGB(6bit) -> 遊戲色盤索引。回傳 (index, exact)"""
    if c6 in PREF: return PREF[c6], True
    if c6 in _exact:
        cand = [i for i in _exact[c6] if i != 0 and i not in ANIM] or [i for i in _exact[c6] if i != 0] or _exact[c6]
        return cand[0], True
    best, bd = None, 1 << 30
    for i, p in enumerate(PAL):
        if i == 0 or i in ANIM: continue
        d = (p[0] - c6[0]) ** 2 + (p[1] - c6[1]) ** 2 + (p[2] - c6[2]) ** 2
        if d < bd: best, bd = i, d
    return best, False

def preset_of(name, preset):
    if preset != 'auto': return preset
    n = name.upper()
    if n.startswith('VENG9'): return 'veng9'
    if re.match(r'TURBO\d+$', n): return 'turbo'
    return 'generic'

def convert(w, h, rows, pal8, preset, outline, keep, key_white=True, log=None):
    """回傳 BM 的像素 bytes 與統計"""
    n = w * h
    px = bytearray(b''.join(rows)); assert len(px) == n
    pal6 = [to6(c) for c in pal8]
    stats = {}
    if keep:                                    # 直接沿用 PCX 索引，只檢查色盤是否與遊戲一致
        for i in set(px):
            if pal6[i] != PAL[i]: stats.setdefault('mismatch', []).append((i, pal6[i], PAL[i]))
        return bytes(px), stats
    lut = {}
    inexact = []
    for i in sorted(set(px)):
        c6 = pal6[i]
        if preset == 'veng9' and key_white and c6 == (63, 63, 63): lut[i] = 0; continue    # 白 = 原版 0 (不畫) 區域
        if preset == 'turbo' and c6 == (0, 0, 0): lut[i] = 0; continue                       # 背景黑 = 0；描邊黑 = 125 (見下)
        j, ex = pick_index(c6)
        lut[i] = j
        if not ex: inexact.append((i, c6, j))
    out = bytearray(n)
    cnt = {}
    for k in range(n):
        j = lut[px[k]]; out[k] = j; cnt[j] = cnt.get(j, 0) + 1
    if preset == 'turbo' and outline != 'off':  # 黑色背景 (0) 中緊貼字形的像素改用 125 (原版的黑描邊)
        fill = {j for j in lut.values() if j not in (0, 125)} - {180}      # 180 = 外框色，不當字形
        nb = [(-1, 0), (1, 0), (0, -1), (0, 1)] if outline == '4' else [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
        src = bytes(out); ch = 0
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                if src[y * w + x] != 0: continue
                for dy, dx in nb:
                    if src[(y + dy) * w + x + dx] in fill:
                        out[y * w + x] = 125; ch += 1; break
        stats['outline'] = ch
    stats['inexact'] = inexact
    stats['anim'] = sum(v for k, v in cnt.items() if k in ANIM)
    stats['lut'] = lut
    return bytes(out), stats

def write_bm(fn, w, h, data):
    open(fn, 'wb').write(b'\0\0\0\0' + struct.pack('<HH', w, h) + data)

def read_bm(fn):
    d = open(fn, 'rb').read()
    if fn.upper().endswith('.BMP'):            # patches\\*.BMP：word(大小) + LZ
        n = struct.unpack('<H', d[:2])[0]; d = st25lz.decompress(d[2:], n)
        if len(d) != n: die('%s: 解壓後 %d bytes，標頭寫 %d' % (fn, len(d), n))
    if len(d) < 8: die('%s 太短' % fn)
    w, h = struct.unpack('<HH', d[4:8])
    if len(d) != 8 + w * h: die('%s: 大小 %d 與標頭 %dx%d 不符 (應為 %d)' % (fn, len(d), w, h, 8 + w * h))
    return w, h, d[8:]

# ------------------------------------------------------------------ 指令
def cmd_pcx2bm(a):
    files = []
    for p in a.files: files += sorted(glob.glob(p)) or [p]
    if not files: die('沒有輸入檔')
    os.makedirs(a.out, exist_ok=True)
    bad = 0
    for fn in files:
        stem = os.path.splitext(os.path.basename(fn))[0].upper()
        if not re.match(r'^[A-Z0-9_]{1,8}$', stem): print('略過 %s：主檔名必須是 1~8 個英數字 (這就是遊戲內的資源名稱)' % fn); bad += 1; continue
        w, h, rows, pal8 = read_pcx(fn)
        exp = SIZES.get(stem) or ((91, 29) if re.match(r'TURBO\d+$', stem) else None)
        if exp and (w, h) != exp:
            if a.patches_only:
                print('注意 %s：尺寸 %dx%d 與原圖 %dx%d 不同 (patches 機制不檢查大小，請確認畫面版面放得下)' % (fn, w, h, exp[0], exp[1]))
            else:
                print('錯誤 %s：尺寸 %dx%d，遊戲需要 %dx%d (ST25BM 的 BM 大小必須與原圖完全相同，否則執行期會拒絕載入)' % (fn, w, h, exp[0], exp[1])); bad += 1; continue
        pr = preset_of(stem, a.preset)
        data, st = convert(w, h, rows, pal8, pr, a.outline, a.keep_indices, not a.no_white_key)
        o = os.path.join(a.out, stem + '.BM')
        if not a.patches_only: write_bm(o, w, h, data)
        pdir = a.patches or (a.out if a.patches_only else None)
        if pdir:                               # 遊戲內建 patches\\名稱.BMP：2 bytes (解壓後大小) + LZ 壓縮的 BM 資源
            os.makedirs(pdir, exist_ok=True)
            o = os.path.join(pdir, stem + '.BMP')
            open(o, 'wb').write(st25lz.make_patch(b'\0\0\0\0' + struct.pack('<HH', w, h) + data))
        print('%s -> %s  (%dx%d, %d bytes, 預設=%s)' % (fn, o, w, h, os.path.getsize(o), 'keep' if a.keep_indices else pr))
        if a.keep_indices:
            for i, c, g in st.get('mismatch', [])[:8]: print('  警告：PCX 索引 %d 的色 %s 與遊戲色盤 %s 不同' % (i, c, g))
            continue
        if st.get('outline'): print('  黑描邊：%d 個像素改用索引 125 (與原版按鈕字形的描邊一致；--outline off 關閉)' % st['outline'])
        if st['inexact']:
            print('  警告：下列顏色不在遊戲色盤內，已改用最接近的顏色：')
            for i, c6, j in st['inexact'][:12]: print('    PCX 索引 %3d  RGB6=%s -> 遊戲索引 %d %s' % (i, c6, j, PAL[j]))
        if st['anim']: print('  注意：有 %d 個像素用到索引 208~215 (遊戲的紅色漸層色盤區，可能會隨遊戲動畫閃動)' % st['anim'])
        if a.report:
            for i, j in sorted(st['lut'].items()): print('    PCX %3d -> 遊戲 %3d  RGB6=%s' % (i, j, PAL[j]))
    if bad: sys.exit(1)

def cmd_bm2patch(a):
    files = []
    for p in a.files: files += sorted(glob.glob(p)) or [p]
    os.makedirs(a.out, exist_ok=True)
    for fn in files:
        stem = os.path.splitext(os.path.basename(fn))[0].upper()
        w, h, px = read_bm(fn)
        o = os.path.join(a.out, stem + '.BMP')
        open(o, 'wb').write(st25lz.make_patch(b'\0\0\0\0' + struct.pack('<HH', w, h) + px)); print('%s -> %s' % (fn, o))

def cmd_bm2pcx(a):
    files = []
    for p in a.files: files += sorted(glob.glob(p)) or [p]
    os.makedirs(a.out, exist_ok=True)
    for fn in files:
        w, h, px = read_bm(fn)
        rows = [px[y * w:(y + 1) * w] for y in range(h)]
        o = os.path.join(a.out, os.path.splitext(os.path.basename(fn))[0] + '.pcx')
        write_pcx(o, w, h, rows, game_pal8()); print('%s -> %s' % (fn, o))

def cmd_info(a):
    files = []
    for p in a.files: files += sorted(glob.glob(p)) or [p]
    for fn in files:
        w, h, px = read_bm(fn)
        cnt = {}
        for v in px: cnt[v] = cnt.get(v, 0) + 1
        print('%s: %dx%d, %d 色' % (fn, w, h, len(cnt)))
        for k, v in sorted(cnt.items(), key=lambda t: -t[1])[:a.top]: print('   索引 %3d  RGB6=%-14s %6d px' % (k, PAL[k], v))

def cmd_palette(a):
    o = a.out or 'GAME.PAL'
    if o.lower().endswith('.pcx'):
        rows = [bytes(range(y * 16, y * 16 + 16)) for y in range(16)]
        write_pcx(o, 16, 16, rows, game_pal8())
    else:
        open(o, 'wb').write(b''.join(bytes(c) for c in game_pal8()))
    print('已寫入', o)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-g', '--game', default='.', help='你的遊戲資料夾 (讀色盤用，預設目前資料夾)')
    sp = ap.add_subparsers(dest='cmd')
    p = sp.add_parser('pcx2bm'); p.add_argument('files', nargs='+'); p.add_argument('-o', '--out', default='ST25BM')
    p.add_argument('--preset', choices=['auto', 'generic', 'veng9', 'turbo'], default='auto')
    p.add_argument('--outline', choices=['4', '8', 'off'], default='4', help='turbo 預設：字形外的黑色像素改用 125 (4 = 上下左右、8 = 含斜角)')
    p.add_argument('--keep-indices', action='store_true', help='不重新對應，直接沿用 PCX 的索引 (PCX 色盤必須就是遊戲色盤)')
    p.add_argument('--no-white-key', action='store_true', help='veng9：不要把純白 (63,63,63) 當成原版的索引 0 區域')
    p.add_argument('--patches-only', action='store_true', help='不輸出 ST25BM\\*.BM，改把 -o 資料夾當成遊戲的 patches\\ (輸出 名稱.BMP)')
    p.add_argument('--patches', metavar='DIR', help='另外輸出遊戲內建 patches 機制用的檔 (DIR\\名稱.bmp，前面多 2 bytes 長度)；備用，一般不需要')
    p.add_argument('--report', action='store_true', help='列出每個 PCX 索引對應到的遊戲索引')
    p.set_defaults(fn=cmd_pcx2bm)
    p = sp.add_parser('bm2patch'); p.add_argument('files', nargs='+'); p.add_argument('-o', '--out', default='patches'); p.set_defaults(fn=cmd_bm2patch)
    p = sp.add_parser('bm2pcx'); p.add_argument('files', nargs='+'); p.add_argument('-o', '--out', default='.'); p.set_defaults(fn=cmd_bm2pcx)
    p = sp.add_parser('info'); p.add_argument('files', nargs='+'); p.add_argument('--top', type=int, default=8); p.set_defaults(fn=cmd_info)
    p = sp.add_parser('palette'); p.add_argument('-o', '--out'); p.set_defaults(fn=cmd_palette)
    a = ap.parse_args()
    if not a.cmd: ap.print_help(); return
    load_game_palette(a.game)
    a.fn(a)

if __name__ == '__main__':
    main()
