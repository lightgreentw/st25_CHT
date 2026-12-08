#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""st25delta — 圖片差異檔 (.DLT)：只記錄「譯圖相對原圖改了哪些像素」，發布時不含任何原版圖片

原理 (和 IPS 補丁一樣)：
  製作 (翻譯者，需要自己的遊戲資料夾 + 譯好的 PCX)：
      st25delta.py make -g 遊戲資料夾 TURBO1.pcx TURBO2.pcx VENG9.pcx ... -o data/images
        → 每張圖一個 名稱.DLT；內容 = 原圖的 CRC32 + 改變的像素 (位置 + 新的色盤索引) 壓縮後的資料，只有中文字與你重畫的部分
  使用 (玩家，st25cht_build 自動呼叫；也可手動)：
      st25delta.py apply -g 遊戲資料夾 data/images/*.DLT -o 遊戲資料夾/patches
        → 讀玩家自己的 DATA.001 取出原圖，確認 CRC 相符，把差異像素套上去，輸出 patches\\名稱.BMP (遊戲引擎內建的取代機制)
  檢查：
      st25delta.py info data/images/*.DLT      顯示每個差異檔的尺寸、改變像素數、占整張圖的比例

比對規則 (make)：PCX 先用 st25bm 的規則轉成遊戲色盤索引 (與你之前實測過的 pcx2bm 完全相同)，再與原圖逐像素比較；
  「RGB 相同、只是索引不同」的像素 (例如原圖用循環色盤 208~215 的紅色漸層) 一律保留原圖的索引，不算改變。
  所以差異檔只含真正換掉的像素；原圖不變的部分 (含動態色盤) 在玩家端原封不動。

差異檔格式 (zlib 壓縮前)：
  "ST25DLT1" | u8 名稱長度 | 名稱 | 3 bytes 類型 (BMP) | u16 寬 | u16 高 | u32 原資源 CRC32 | u32 區段數
  每個區段：varint 略過的像素數 | varint 長度 | 長度個新索引       (varint = LEB128，像素依列優先排列)
"""
import sys, os, struct, zlib, argparse, glob

MAGIC = b'ST25DLT1'
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import st25res, st25lz

class DeltaError(Exception):
    pass

def _varint(n):
    o = bytearray()
    while True:
        b = n & 0x7f
        n >>= 7
        if n:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)

def _rvar(b, p):
    n = 0; sh = 0
    while True:
        if p >= len(b):
            raise DeltaError('差異檔損毀 (資料不足)')
        c = b[p]; p += 1
        n |= (c & 0x7f) << sh
        sh += 7
        if not c & 0x80:
            return n, p

def make_delta(name, orig, new_px, w, h, typ='BMP'):
    """orig = 原資源 bytes (4 bytes 0 + 寬 + 高 + 像素)；new_px = 譯圖像素 (已轉成遊戲索引，已套用 RGB 相同則保留原索引)。"""
    ow, oh = struct.unpack('<HH', orig[4:8])
    if (ow, oh) != (w, h) or len(orig) != 8 + w * h or len(new_px) != w * h:
        raise DeltaError('%s：尺寸與原圖不同 (原圖 %dx%d，譯圖 %dx%d)；差異檔只能用於同尺寸的圖' % (name, ow, oh, w, h))
    px = orig[8:]
    runs = bytearray(); n = 0; i = 0; last = 0; total = len(px)
    while i < total:
        if px[i] == new_px[i]:
            i += 1; continue
        j = i
        while j < total and px[j] != new_px[j]:
            j += 1
        runs += _varint(i - last) + _varint(j - i) + bytes(new_px[i:j])
        last = j; i = j; n += 1
    nm = name.encode('ascii')
    body = MAGIC + bytes([len(nm)]) + nm + typ.encode('ascii').ljust(3, b'\0') + struct.pack('<HHII', w, h, zlib.crc32(orig) & 0xffffffff, n) + bytes(runs)
    return zlib.compress(body, 9)

def parse_delta(data):
    try:
        b = zlib.decompress(data)
    except zlib.error:
        raise DeltaError('不是有效的差異檔 (zlib 解壓失敗)')
    if b[:8] != MAGIC:
        raise DeltaError('不是 ST25 差異檔')
    ln = b[8]
    name = b[9:9 + ln].decode('ascii'); p = 9 + ln
    typ = b[p:p + 3].rstrip(b'\0').decode('ascii'); p += 3
    w, h, crc, n = struct.unpack('<HHII', b[p:p + 12]); p += 12
    runs = []
    pos = 0
    for _ in range(n):
        skip, p = _rvar(b, p)
        l, p = _rvar(b, p)
        if p + l > len(b):
            raise DeltaError('差異檔損毀 (區段超出)')
        pos += skip
        runs.append((pos, b[p:p + l])); pos += l; p += l
    if pos > w * h:
        raise DeltaError('差異檔損毀 (像素位置超出圖片)')
    return dict(name=name, type=typ, w=w, h=h, crc=crc, runs=runs)

def apply_delta(d, orig):
    """d = parse_delta 的結果；orig = 玩家原圖資源 bytes → 回傳套用後的資源 bytes。CRC 不符就 raise。"""
    c = zlib.crc32(orig) & 0xffffffff
    if c != d['crc']:
        raise DeltaError('%s：你的遊戲裡的原圖 (CRC %08x) 與製作差異檔時的原圖 (CRC %08x) 不同，不是同一個版本，無法套用' % (d['name'], c, d['crc']))
    w, h = struct.unpack('<HH', orig[4:8])
    if (w, h) != (d['w'], d['h']):
        raise DeltaError('%s：尺寸不符' % d['name'])
    px = bytearray(orig[8:])
    for pos, data in d['runs']:
        px[pos:pos + len(data)] = data
    return orig[:8] + bytes(px)

def load_originals(gd, names):
    """從玩家的遊戲資料夾取出原圖資源 → {NAME: bytes}"""
    ents, D = st25res.entries(gd)
    want = {(n.upper(), 'BMP') for n in names}
    got = {}
    for nm, ty, pos, dl in ents:
        if (nm, ty) in want and nm not in got:
            got[nm] = st25res.get(D, pos, dl)
    return got

def apply_files(gd, dlt_files, outdir, log=print):
    """套用多個 .DLT；回傳 {檔名(大寫 NAME.BMP): patch bytes}"""
    ds = []
    for fn in dlt_files:
        try:
            ds.append((fn, parse_delta(open(fn, 'rb').read())))
        except DeltaError as e:
            raise DeltaError('%s：%s' % (os.path.basename(fn), e))
    origs = load_originals(gd, [d['name'] for _, d in ds])
    out = {}
    for fn, d in ds:
        nm = d['name'].upper()
        if nm not in origs:
            raise DeltaError('%s：你的遊戲裡找不到 %s.BMP' % (os.path.basename(fn), nm))
        data = apply_delta(d, origs[nm])
        out['%s.%s' % (nm, d['type'].upper())] = st25lz.make_patch(data)
    return out

# ------------------------------------------------------------------ 製作 (需要 st25bm.py)
_pal_ok = set()
def convert_pcx(name, pcx, orig, gd):
    import st25bm
    if gd not in _pal_ok:
        st25bm.load_game_palette(gd); _pal_ok.add(gd)      # 色盤從玩家/譯者自己的遊戲資料夾讀，工具不內建
    w, h, rows, pal8 = st25bm.read_pcx(pcx)
    pr = st25bm.preset_of(name, 'auto')
    data, st = st25bm.convert(w, h, rows, pal8, pr, '4', False, True)
    ow, oh = struct.unpack('<HH', orig[4:8])
    if (w, h) != (ow, oh):
        raise DeltaError('%s：PCX 尺寸 %dx%d 與原圖 %dx%d 不同' % (name, w, h, ow, oh))
    P = st25bm.PAL
    opx = orig[8:]
    fin = bytearray(data)
    keep = 0
    for i in range(len(opx)):
        a, b = opx[i], data[i]
        if a != b and a != 0 and P[a] == P[b]:        # RGB 相同 → 保留原圖索引 (含循環色盤)
            fin[i] = a; keep += 1
    return w, h, bytes(fin), st, keep

def cmd_make(a):
    files = []
    for p in a.files:
        files += sorted(glob.glob(p)) or [p]
    if not files:
        sys.exit('沒有輸入檔')
    names = [os.path.splitext(os.path.basename(f))[0].upper() for f in files]
    origs = load_originals(a.game, names)
    os.makedirs(a.out, exist_ok=True)
    for f, nm in zip(files, names):
        if nm not in origs:
            print('略過 %s：遊戲裡沒有 %s.BMP' % (f, nm)); continue
        try:
            w, h, px, st, keep = convert_pcx(nm, f, origs[nm], a.game)
            dl = make_delta(nm, origs[nm], px, w, h)
        except DeltaError as e:
            sys.exit('錯誤：%s' % e)
        o = os.path.join(a.out, nm + '.DLT')
        open(o, 'wb').write(dl)
        d = parse_delta(dl)
        ch = sum(len(x) for _, x in d['runs'])
        print('%s -> %s  %dx%d  改變 %d 像素 (%.1f%%)，%d 個區段，%d bytes；RGB 相同保留原索引 %d 個' % (
            f, o, w, h, ch, 100.0 * ch / (w * h), len(d['runs']), len(dl), keep))
        if st.get('inexact'):
            print('  警告：有 %d 種顏色不在遊戲色盤內，已換成最接近的顏色' % len(st['inexact']))
        if ch > 0.6 * w * h:
            print('  警告：超過 60%% 的像素不同，這張差異檔幾乎等於整張新圖；請確認譯圖是在原圖上修改的')

def cmd_apply(a):
    files = []
    for p in a.files:
        files += sorted(glob.glob(p)) or [p]
    try:
        out = apply_files(a.game, files, a.out)
    except DeltaError as e:
        sys.exit('錯誤：%s' % e)
    os.makedirs(a.out, exist_ok=True)
    for n, d in sorted(out.items()):
        open(os.path.join(a.out, n), 'wb').write(d)
        print('已輸出 %s (%d bytes)' % (os.path.join(a.out, n), len(d)))

def cmd_info(a):
    files = []
    for p in a.files:
        files += sorted(glob.glob(p)) or [p]
    for f in files:
        d = parse_delta(open(f, 'rb').read())
        ch = sum(len(x) for _, x in d['runs'])
        print('%s: %s.%s %dx%d  原圖 CRC %08x  改變 %d 像素 (%.1f%%)，%d 區段，檔案 %d bytes' % (
            os.path.basename(f), d['name'], d['type'], d['w'], d['h'], d['crc'], ch, 100.0 * ch / (d['w'] * d['h']), len(d['runs']), os.path.getsize(f)))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd')
    p = sp.add_parser('make'); p.add_argument('files', nargs='+'); p.add_argument('-g', '--game', required=True); p.add_argument('-o', '--out', default='images'); p.set_defaults(fn=cmd_make)
    p = sp.add_parser('apply'); p.add_argument('files', nargs='+'); p.add_argument('-g', '--game', required=True); p.add_argument('-o', '--out', default='patches'); p.set_defaults(fn=cmd_apply)
    p = sp.add_parser('info'); p.add_argument('files', nargs='+'); p.set_defaults(fn=cmd_info)
    a = ap.parse_args()
    if not a.cmd:
        ap.print_help(); return
    a.fn(a)

if __name__ == '__main__':
    main()
