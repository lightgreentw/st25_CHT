#!/usr/bin/env python3
"""ST25 (Star Trek 25th Anniversary, Interplay 引擎) 的 LZ 壓縮 / 解壓，與 DATA.001 內資源、patches\\ 檔案相同格式。

格式 (由遊戲的 0x6e0:0x17a / 0x2ec 解壓函式反組譯而得)：
  旗標位元組 (LSB 先)：1 = 字面值 1 byte；0 = 比對 2 bytes (little-endian word w)：
    長度 = (w & 15) + 3 (3..18)；距離 = w >> 4 (1..4095)；
    距離 1 = 重複前一個位元組 (連續填滿)，距離 >= 2 = 從輸出往回 距離 個位元組複製 (可重疊)。
  每 8 個項目一個旗標位元組；最後一組不滿 8 項沒有關係 (解壓端在輸入用完時停止)。
patches\\名稱.類型 檔案 = 2 bytes (小端，解壓後大小) + 上述壓縮串流。
"""
import struct

def decompress(src, outlen=None):
    out = bytearray(); pos = 0; n = len(src)
    while pos < n and (outlen is None or len(out) < outlen):
        fl = src[pos]; pos += 1
        for b in range(8):
            if pos >= n or (outlen is not None and len(out) >= outlen): break
            if fl >> b & 1:
                out.append(src[pos]); pos += 1
            else:
                w = src[pos] | src[pos + 1] << 8; pos += 2
                d = w >> 4; ln = (w & 15) + 3
                # 原版資源偶爾會往「輸出開頭之前」比對 (遊戲緩衝區當時是 0)；這裡當 0 處理。自己壓縮的檔案不會這樣
                for _ in range(ln): out.append(out[-d] if 0 < d <= len(out) else 0)
    return bytes(out)

def compress(data, max_chain=64):
    """貪婪 + 雜湊鏈；比對最少 3 bytes。"""
    n = len(data); out = bytearray()
    head = {}; prev = [-1] * n
    def ins(i):
        if i + 2 < n:
            k = data[i] | data[i + 1] << 8 | data[i + 2] << 16
            prev[i] = head.get(k, -1); head[k] = i
    items = []           # ('L', byte) / ('M', dist, len)
    i = 0
    while i < n:
        best_len = 0; best_d = 0
        if i + 2 < n:
            k = data[i] | data[i + 1] << 8 | data[i + 2] << 16
            j = head.get(k, -1); chain = 0
            lim = min(18, n - i)
            while j >= 0 and chain < max_chain and i - j <= 4095:
                l = 0
                while l < lim and data[j + l] == data[i + l]: l += 1
                if l > best_len:
                    best_len = l; best_d = i - j
                    if l == lim: break
                j = prev[j]; chain += 1
        if best_len >= 3:
            items.append(('M', best_d, best_len))
            for t in range(best_len): ins(i + t)
            i += best_len
        else:
            items.append(('L', data[i]))
            ins(i); i += 1
    for g in range(0, len(items), 8):
        grp = items[g:g + 8]; fl = 0; body = bytearray()
        for b, it in enumerate(grp):
            if it[0] == 'L': fl |= 1 << b; body.append(it[1])
            else: body += struct.pack('<H', it[1] << 4 | (it[2] - 3))
        out.append(fl); out += body
    return bytes(out)

def make_patch(data):
    """patches\\ 檔案內容：word(解壓後大小) + 壓縮串流"""
    if len(data) > 0xFFFF: raise ValueError('資源超過 65535 bytes')
    return struct.pack('<H', len(data)) + compress(data)

if __name__ == '__main__':
    import sys, os, random
    # 自我測試：隨機資料 / 重複資料 / 全 0
    random.seed(1)
    for data in (b'', b'a', b'ab', b'abc', bytes(100), bytes(range(256)) * 5, os.urandom(3000),
                 bytes(random.choice(b'abcd') for _ in range(20000)), b'xyz' * 7000):
        assert decompress(compress(data), len(data)) == data, len(data)
    print('st25lz self-test OK')
