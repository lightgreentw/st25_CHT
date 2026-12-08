#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""st25res — Star Trek 25th Anniversary (Interplay 引擎) 資源檔工具：列出 / 取出 / 打包成 patches\\ 檔案

遊戲啟動時會掃描「遊戲資料夾\\patches\\」：只要有 名稱.類型 檔 (例如 TURBO2.BMP、VENG9.BMP、某個 .TXT)，
就會取代 DATA.001 裡同名同類型的資源 (名稱最多 8 字元、類型 2~3 字元，必須是 DATA.DIR 裡已存在的資源)。
檔案內容 = 2 bytes (小端，解壓後大小) + LZ 壓縮串流 (與 DATA.001 內部相同)。

  st25res.py list    [遊戲資料夾]                       列出所有資源 (名稱.類型、解壓後大小)；群組 (如 TURBO1~6) 會展開
  st25res.py extract [遊戲資料夾] 名稱.類型 ... [-o 資料夾]   取出原版資源 (解壓後的原始內容) 存成 名稱.類型；可用 --all / --type BMP
  st25res.py pack    檔案 ... [-o patches]               把「解壓後的原始內容」檔 (名稱.類型) 壓縮成 patches\\ 用的檔案
  st25res.py unpack  patches\\名稱.類型 ... [-o 資料夾]      把 patches 檔還原成原始內容 (檢查用)

典型流程 (換文字或圖)： extract → 修改內容 → pack → 把 patches 資料夾放進遊戲資料夾。
注意：patches 取代的是「整個資源」，內容格式必須與原版同類型資源相同；BMP 的轉換請用 st25bm.py。
"""
import sys, os, struct, argparse, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import st25lz

def ci(gd, name):
    """在資料夾 gd 找檔名 name (不分大小寫，Linux/macOS 的小寫檔名也能用)；找不到回傳 None"""
    p = os.path.join(gd, name)
    if os.path.exists(p): return p
    try:
        for fn in os.listdir(gd):
            if fn.upper() == name.upper(): return os.path.join(gd, fn)
    except OSError:
        pass
    return None

def load(gd):
    def f(n):
        p = ci(gd, n)
        if p is None: raise FileNotFoundError(os.path.join(gd, n))
        return open(p, 'rb').read()
    return f('DATA.DIR'), f('DATA.RUN'), f('DATA.001')

def entries(gd):
    """→ [(NAME, TYPE, pos, dl)]，群組已展開；pos = DATA.001 內資源 (4 bytes 標頭: dl, cl) 的位置"""
    DIR, RUN, D = load(gd); out = []
    for i in range(len(DIR) // 14):
        r = DIR[i * 14:i * 14 + 14]
        nm = r[:8].rstrip(b'\0'); ty = r[8:11].rstrip(b'\0').decode('latin-1')
        v = struct.unpack('<I', r[10:14])[0]
        if v >> 31:
            cnt = (v >> 24) & 0x7f; off = (v >> 8) & 0xffff
            pos = int.from_bytes(RUN[off:off + 3], 'little')
            sizes = [int.from_bytes(RUN[off + 3 + 2 * j:off + 5 + 2 * j], 'little') for j in range(cnt - 1)]
            for k in range(cnt):
                n2 = nm[:-1] + bytes([nm[-1] + k])
                out.append((n2.decode('latin-1').upper(), ty.upper(), pos, struct.unpack('<H', D[pos:pos + 2])[0]))
                if k < cnt - 1: pos += sizes[k] & 0xfffe
        else:
            pos = (v >> 8) & 0xffffff
            out.append((nm.decode('latin-1').upper(), ty.upper(), pos, struct.unpack('<H', D[pos:pos + 2])[0]))
    return out, D

def get(D, pos, dl):
    # 少數原版資源標頭的 cl 欄位不準 (遊戲走串流解壓，不用 cl)，所以不依賴 cl，解到 dl 個位元組為止
    return st25lz.decompress(D[pos + 4:pos + 4 + dl * 9 // 8 + 64], dl)[:dl]

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd')
    p = sp.add_parser('list'); p.add_argument('dir', nargs='?', default='.'); p.add_argument('--type')
    p = sp.add_parser('extract'); p.add_argument('args', nargs='*'); p.add_argument('-o', '--out', default='extracted')
    p.add_argument('--all', action='store_true'); p.add_argument('--type')
    p = sp.add_parser('pack'); p.add_argument('files', nargs='+'); p.add_argument('-o', '--out', default='patches')
    p = sp.add_parser('unpack'); p.add_argument('files', nargs='+'); p.add_argument('-o', '--out', default='.')
    a = ap.parse_args()
    if a.cmd == 'list':
        ents, D = entries(a.dir)
        for nm, ty, pos, dl in ents:
            if a.type and ty != a.type.upper(): continue
            print('%-8s.%-3s %6d bytes' % (nm, ty, dl))
        print(len(ents), '個資源')
    elif a.cmd == 'extract':
        gd = '.'; names = list(a.args)
        if names and os.path.isdir(names[0]): gd = names.pop(0)
        ents, D = entries(gd); want = {n.upper() for n in names}
        os.makedirs(a.out, exist_ok=True); n = 0
        for nm, ty, pos, dl in ents:
            if not (a.all or (a.type and ty == a.type.upper()) or '%s.%s' % (nm, ty) in want): continue
            open(os.path.join(a.out, '%s.%s' % (nm, ty)), 'wb').write(get(D, pos, dl)); n += 1
        print('取出', n, '個 ->', a.out)
    elif a.cmd == 'pack':
        os.makedirs(a.out, exist_ok=True)
        for p_ in a.files:
            for fn in sorted(glob.glob(p_)) or [p_]:
                base = os.path.basename(fn).upper(); nm, _, ty = base.partition('.')
                if not (1 <= len(nm) <= 8 and 1 <= len(ty) <= 3): sys.exit('%s：檔名必須是 名稱(1~8).類型(1~3)' % fn)
                o = os.path.join(a.out, base); data = open(fn, 'rb').read()
                open(o, 'wb').write(st25lz.make_patch(data)); print('%s -> %s (%d -> %d bytes)' % (fn, o, len(data), os.path.getsize(o)))
    elif a.cmd == 'unpack':
        os.makedirs(a.out, exist_ok=True)
        for p_ in a.files:
            for fn in sorted(glob.glob(p_)) or [p_]:
                d = open(fn, 'rb').read(); n = struct.unpack('<H', d[:2])[0]; raw = st25lz.decompress(d[2:], n)
                if len(raw) != n: sys.exit('%s：解壓後 %d bytes，標頭寫 %d' % (fn, len(raw), n))
                o = os.path.join(a.out, os.path.basename(fn)); open(o, 'wb').write(raw); print('%s -> %s (%d bytes)' % (fn, o, n))
    else: ap.print_help()

if __name__ == '__main__':
    main()
