#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""st25exe — STARTREK.EXE -> ST25CHT.EXE 補丁模組 (純 Python 標準函式庫，不需要 capstone / nasm)

這是 csrc/st25patch.c 的逐行移植：輸出與 C 版、與舊的 mkexe.py 逐位元組相同。
做的事：
  1. 解開 EXEPACK
  2. 檢查 23 個補丁位置的原始位元組，以及 13 段程式區段的 CRC32 (確認是已驗證過的版本)
  3. 在 DGROUP 前面插入 hook 段 (cjk25.bin)，平移重定位與 SS，補上 far call / far jmp
  4. 輸出一般 (未壓縮) MZ EXE，並模擬 DOS 載入器對原版/新版各重定位一次，逐位元組比對 (差異只能是「重定位平移 + 補丁位元組」)

本模組不含任何遊戲資料，只有「要改哪些位元組」的描述；原版 EXE 由使用者提供。

命令列：
  st25exe.py [-h cjk25.bin] [--force] [--no-verify] STARTREK.EXE ST25CHT.EXE
  st25exe.py --verify STARTREK.EXE ST25CHT.EXE
  st25exe.py --info STARTREK.EXE
"""
import sys, os, struct, zlib

class PatchError(Exception):
    pass

def rd16(b, p):
    return b[p] | (b[p + 1] << 8)

def wr16(b, p, v):
    b[p] = v & 0xff
    b[p + 1] = (v >> 8) & 0xff

def crc32(b):
    return zlib.crc32(bytes(b)) & 0xffffffff

# ------------------------------------------------------------------ EXEPACK 解壓
class Unpacked:
    pass

def unpack_exepack(f):
    f = bytes(f)
    if len(f) < 28 or rd16(f, 0) != 0x5a4d:
        raise PatchError('not an MZ executable')
    lp, pg, hdrp = rd16(f, 2), rd16(f, 4), rd16(f, 8)
    u = Unpacked()
    u.minb, u.maxb = rd16(f, 10), rd16(f, 12)
    cs = rd16(f, 22)
    hdr = hdrp * 16
    size = (pg - 1) * 512 + lp if lp else pg * 512
    if size > len(f) or hdr >= size:
        raise PatchError('bad MZ header')
    img = f[hdr:size]
    isz = len(img)
    base = cs * 16
    if base + 18 > isz:
        raise PatchError('bad entry point')
    if rd16(img, base + 16) == 0x4252:          # 'RB'，16 位元組標頭
        u.rip, u.rcs = rd16(img, base), rd16(img, base + 2)
        u.rsp, u.rss = rd16(img, base + 8), rd16(img, base + 10)
        dest = rd16(img, base + 12)
    elif rd16(img, base + 14) == 0x4252:        # 14 位元組標頭
        u.rip, u.rcs = rd16(img, base), rd16(img, base + 2)
        u.rsp, u.rss = rd16(img, base + 8), rd16(img, base + 10)
        dest = rd16(img, base + 12)
    else:
        raise PatchError("not an EXEPACK-compressed EXE (no 'RB' signature)")
    u.img_len = dest * 16
    dst = bytearray(u.img_len)
    srcp = base - 1
    while srcp > 0 and img[srcp] == 0xFF:
        srcp -= 1
    d = u.img_len
    while True:
        if srcp < 3:
            raise PatchError('EXEPACK data corrupt (source underrun)')
        op = img[srcp]
        ln = (img[srcp - 1] << 8) | img[srcp - 2]
        srcp -= 3
        if (op & 0xFE) == 0xB0:                 # 填充
            if ln > d:
                raise PatchError('EXEPACK data corrupt (dest underrun)')
            v = img[srcp]
            srcp -= 1
            d -= ln
            dst[d:d + ln] = bytes([v]) * ln
        elif (op & 0xFE) == 0xB2:               # 複製
            if ln > d or ln > srcp + 1:
                raise PatchError('EXEPACK data corrupt (copy underrun)')
            d -= ln
            dst[d:d + ln] = img[srcp - ln + 1:srcp + 1]
            srcp -= ln
        else:
            raise PatchError('EXEPACK bad opcode 0x%02x' % op)
        if op & 1:
            break
    n = min(srcp + 1, u.img_len)
    dst[0:n] = img[0:n]
    u.img = dst
    key = b'Packed file is corrupt'
    i = img.find(key, base)
    if i < 0:
        raise PatchError('cannot find EXEPACK relocation table')
    p = i + len(key)
    u.rel = []
    for seg in range(16):
        if p + 2 > isz:
            raise PatchError('relocation table truncated')
        c = rd16(img, p); p += 2
        for _ in range(c):
            if p + 2 > isz or len(u.rel) >= 65536:
                raise PatchError('relocation table truncated')
            u.rel.append(seg * 0x10000 + rd16(img, p)); p += 2
    return u

# ------------------------------------------------------------------ 補丁描述
DG_SEG = 0x35a5
DG_LIN = DG_SEG * 16
IMG_LEN = 0x39e60
ORIG_CS, ORIG_IP = 0x2505, 0x09a6
BASEB = 0x1000

S1, S2, S3, S4, S4B, S4C, S5, S6, S8, S9 = 0, 3, 6, 9, 12, 15, 18, 21, 30, 33
S10, S11, S12, S13, S14, S15, S16, S17, S19, S20, S23, S24 = 48, 51, 54, 57, 68, 79, 82, 85, 91, 106, 88, 113

P1, P2, P3, P4, P5, P6, P7 = 0x22b8b, 0x22c3f, 0x6a66, 0x6d24, 0x6d0a, 0x6a97, 0x6a86
W1, W2, W3, C1, M1, T1 = 0x122d0, 0x122ff, 0x1235c, 0x12347, 0x11c09, 0x12748
L1, L2, Q1, Q2 = 0x62dd, 0x64e6, 0x6638, 0x662e
D1, D2, D3, D4, D6, D7 = 0x1d0d4, 0x1abaa, 0x19f5d, 0x234cd, 0x203b4, 0x9bfd

ORIG = [
    (P1, '25ff00c1e006'), (P2, '8b5e06ff770a'), (P3, '9a1a08a20d'), (P4, '9aba09a20d'),
    (P5, '8b46fed1e0d1e0d1e0050400'), (P6, '8b86ccfed1e0d1e0d1e0050800'), (P7, '8b86cefed1e0d1e0d1e0050800'),
    (W1, '9a1a08a20d'), (W2, '9a1a08a20d'), (W3, '9a1a08a20d'), (C1, '9a7909de16'), (T1, '833ec4d100'),
    (M1, '9ad5398e0e'), (Q1, '9afb09a20d'), (L1, '9a6a060e06'), (L2, '83be7eff00'), (Q2, '6a0c'),
    (D1, '3d00007503e9c5f8'), (D2, 'c80e00005657'), (D3, 'c80400005657'), (D4, 'c81200005657a1ee55'),
    (D6, 'c882000056'), (D7, 'c812000056'),
]
# (下限, 上限, CRC32)：補丁前後必須相同的程式區段
REGIONS = [
    (0x22961, 0x22EC1, 0xE3223914), (0x122B5, 0x12374, 0xBCAF1EA0), (0x126A7, 0x127D5, 0x5BBE50A0),
    (0x1218C, 0x12243, 0x43C9CA20), (0x65AB, 0x6667, 0x685725B0), (0x1C64A, 0x1D2B0, 0x15E06F78),
    (0x1ABAA, 0x1ADC3, 0x5A86B4F1), (0x19F5D, 0x1A09F, 0xFC2843A4), (0x234CD, 0x2358A, 0x5609A5F4),
    (0x697A, 0x6D80, 0x56DE34BC), (0x62B9, 0x6531, 0xE2799F7A), (0x203B4, 0x20512, 0x200AC1D0),
    (0x9BFD, 0x9F24, 0x59686B4E),
]
KNOWN_IMAGE_CRC = 0x67E1E0FD     # GOG 版解開後整個 image

def check_original(img, force=False, log=None):
    """檢查補丁位置與程式區段；回傳不符的區段數。補丁位置不符一律拒絕。"""
    bad = 0
    for addr, hx in ORIG:
        if bytes(img[addr:addr + len(hx) // 2]) != bytes.fromhex(hx):
            if log: log('  patch site 0x%05x: unexpected bytes' % addr)
            bad += 1
    if bad:
        raise PatchError('%d patch site(s) do not match; this STARTREK.EXE is not a supported version' % bad)
    for lo, hi, crc in REGIONS:
        c = crc32(img[lo:hi])
        if c != crc:
            if log: log('  code region 0x%05x-0x%05x differs (crc %08x, expected %08x)' % (lo, hi, c, crc))
            bad += 1
    if bad and not force:
        raise PatchError('%d code region(s) differ from the verified version (use --force to override)' % bad)
    return bad

# ------------------------------------------------------------------ 建置
def build_exe(u, code, log=None):
    code = bytes(code)
    codelen = len(code)
    if codelen < 90:
        raise PatchError('hook file too small')
    retseg_off = rd16(code, 24)
    total = rd16(code, 26)
    if codelen != total:
        raise PatchError('hook length %d != header end_of_all %d' % (codelen, total))
    if codelen > 65535:
        raise PatchError('hook too large')
    if u.img_len != IMG_LEN:
        raise PatchError('unpacked image length 0x%x, expected 0x%x' % (u.img_len, IMG_LEN))
    if bytes(u.img[DG_LIN + 8:DG_LIN + 27]) != b'MS Run-Time Library':
        raise PatchError('DGROUP not at expected position')
    if u.rcs != ORIG_CS or u.rip != ORIG_IP:
        raise PatchError('unexpected original entry point %04x:%04x' % (u.rcs, u.rip))
    if not all(code[o] == 0xE9 for o in (33, 48, 51, 54, 57, 68, 79, 82, 85, 88, 91, 106, 113)):
        raise PatchError('hook entry table layout mismatch (wrong cjk25.bin version?)')
    for lo, hi, nm in ((36, 48, 'words 36..47'), (60, 68, 'words 60..67'), (71, 79, 'words 71..78'),
                       (94, 102, 'words 94..101'), (102, 106, 'words 102..105'), (109, 113, 'words 109..112'),
                       (116, 127, 'bytes 116..126')):
        if any(code[lo:hi]):
            raise PatchError('hook header %s must be zero' % nm)
    N = (codelen + 15) // 16
    seg_bytes_len = N * 16
    img = bytearray(u.img)

    def far(b, a, op, ent):
        b[a] = op
        wr16(b, a + 1, ent)
        wr16(b, a + 3, DG_SEG)

    # P1 / P2 / T1 / L2 / Q2
    far(img, P1, 0x9a, S1); img[P1 + 5] = 0x90
    far(img, P2, 0xea, S2); img[P2 + 5] = 0x90
    seen = set(u.rel)
    for a in (P3, P4, W1, W2, W3, C1, M1, Q1, L1):
        if (a + 3) not in seen:
            raise PatchError('expected relocation at 0x%x missing' % (a + 3))
    if (T1 + 3) in seen or (L2 + 3) in seen:
        raise PatchError('unexpected relocation at T1/L2')
    img[T1] = 0x9a; wr16(img, T1 + 1, S6); wr16(img, T1 + 3, DG_SEG)
    img[L2] = 0x9a; wr16(img, L2 + 1, S24); wr16(img, L2 + 3, DG_SEG)
    img[Q2 + 1] = 0x14
    # 插入新段
    new_img = bytearray(u.img_len + seg_bytes_len)
    new_img[0:DG_LIN] = img[0:DG_LIN]
    new_img[DG_LIN:DG_LIN + codelen] = code
    new_img[DG_LIN + seg_bytes_len:] = img[DG_LIN:]
    relocs = []
    for lin in u.rel:
        val = rd16(img, lin)
        nl = lin + (seg_bytes_len if lin >= DG_LIN else 0)
        if val >= DG_SEG:
            wr16(new_img, nl, (val + N) & 0xffff)
        relocs.append(nl)
    for a, ent in ((P3, S4B), (P4, S3), (W1, S4C), (W2, S4), (W3, S4), (C1, S5), (M1, S8), (Q1, S10), (L1, S23)):
        far(new_img, a, 0x9a, ent)
    far(new_img, D1, 0x9a, S11)
    far(new_img, D2, 0xea, S12)
    far(new_img, D3, 0xea, S13)
    far(new_img, D4, 0xea, S14)
    far(new_img, D6, 0xea, S19)
    far(new_img, D7, 0xea, S20)
    for a, nb, ent in ((P5, 12, S17), (P6, 13, S16), (P7, 13, S15)):
        far(new_img, a, 0x9a, ent)
        for k in range(5, nb):
            new_img[a + k] = 0x90
    for a in (P1, P2, T1, L2, D1, D2, D3, D4, D6, D7, P5, P6, P7):
        relocs.append(a + 3)
    relocs.append(DG_LIN + retseg_off)
    # hook 標頭字
    H = DG_LIN
    for off, v in ((36, u.rip), (38, u.rcs), (40, 0x09ba), (42, 0x0da2), (44, 0x09fb), (46, 0x0da2),
                   (60, 0x172a + 5), (62, 0x1948), (64, 0x0add + 5), (66, 0x1948),
                   (71, 0x125d + 5), (73, 0x2227), (75, 0x125d), (77, 0x2227),
                   (94, 0x066a), (96, 0x060e), (98, 0x00bf), (100, 0x08a9),
                   (116, 0x1b1e), (118, 0x16de),
                   (102, 0x12e4 + 5), (104, 0x1f0d), (109, 0x04dd + 5), (111, 0x0972)):
        wr16(new_img, H + off, v)
    for off in (38, 42, 46, 62, 66, 73, 77, 96, 100, 104, 111, 116, 118):
        relocs.append(H + off)
    wr16(new_img, H + retseg_off, 0x2227)
    relocs = sorted(set(relocs))
    # MZ 標頭
    n_rel = len(relocs)
    hdr_bytes = 0x1c + 4 * n_rel
    hdr_paras = ((hdr_bytes + 511) // 512) * 32
    img_len = u.img_len + seg_bytes_len
    total_bytes = hdr_paras * 16 + img_len
    pages = (total_bytes + 511) // 512
    last = total_bytes % 512
    new_ss = u.rss + N
    orig_total = 0x4482
    if orig_total != u.rss + u.rsp // 16:
        raise PatchError('unexpected stack layout (ss=%04x sp=%04x)' % (u.rss, u.rsp))
    min_alloc = orig_total + N - (img_len + 15) // 16
    out = bytearray(total_bytes)
    for off, v in ((0, 0x5a4d), (2, last), (4, pages), (6, n_rel), (8, hdr_paras), (10, min_alloc),
                   (12, 0xffff), (14, new_ss), (16, u.rsp), (18, 0), (20, S9), (22, DG_SEG), (24, 0x1c), (26, 0)):
        wr16(out, off, v & 0xffff)
    for i, r in enumerate(relocs):
        wr16(out, 0x1c + 4 * i, r & 0xf)
        wr16(out, 0x1c + 4 * i + 2, r >> 4)
    out[hdr_paras * 16:hdr_paras * 16 + img_len] = new_img
    if log:
        log('unpacked image 0x%x -> new image 0x%x, hook segment %d paragraphs (%d bytes)' % (u.img_len, img_len, N, seg_bytes_len))
        log('new DGROUP 0x%x, new SS 0x%x, minalloc 0x%x, relocations %d -> %d' % (DG_SEG + N, new_ss, min_alloc, len(u.rel), n_rel))
    return bytes(out)

# ------------------------------------------------------------------ 驗證
PATCH_RANGES = [(P1, 6), (P2, 6), (P3, 5), (P4, 5), (P5, 12), (P6, 13), (P7, 13), (W1, 5), (W2, 5), (W3, 5),
                (C1, 5), (T1, 5), (M1, 5), (Q1, 5), (L1, 5), (L2, 5), (Q2 + 1, 1), (D1, 5), (D2, 5), (D3, 5),
                (D4, 5), (D6, 5), (D7, 5)]
PATCH_SET = set()
for _a, _l in PATCH_RANGES:
    PATCH_SET.update(range(_a, _a + _l))

def verify_exe(u, f, code, log=print):
    """成功回傳 True。"""
    f = bytes(f); code = bytes(code)
    errors = []
    def err(m):
        errors.append(m)
        log('verify: ' + m)
    if len(f) < 28 or rd16(f, 0) != 0x5a4d:
        err('not MZ'); return False
    last, pages, nrel, hdrp = rd16(f, 2), rd16(f, 4), rd16(f, 6), rd16(f, 8)
    ss, sp, ip, cs, relo = rd16(f, 14), rd16(f, 16), rd16(f, 20), rd16(f, 22), rd16(f, 24)
    size = (pages - 1) * 512 + (last if last else 512)
    if size != len(f):
        err('size field %d != file length %d' % (size, len(f))); return False
    nlen = len(f) - hdrp * 16
    if nlen < u.img_len:
        err('image too short'); return False
    N = (nlen - u.img_len) // 16
    if nlen != u.img_len + N * 16:
        err('image length not paragraph aligned'); return False
    if ss != u.rss + N or sp != u.rsp or cs != DG_SEG or ip != S9:
        err('bad entry/stack in header')
    o = bytearray(u.img)
    n = bytearray(f[hdrp * 16:hdrp * 16 + nlen])
    for r in u.rel:
        wr16(o, r, (rd16(o, r) + BASEB) & 0xffff)
    relseen = set()
    for i in range(nrel):
        off, seg = rd16(f, relo + 4 * i), rd16(f, relo + 4 * i + 2)
        lin = seg * 16 + off
        if lin + 2 > nlen:
            err('relocation outside image'); return False
        if lin in relseen:
            err('duplicate relocation')
        relseen.add(lin)
        wr16(n, lin, (rd16(n, lin) + BASEB) & 0xffff)
    raw = f[hdrp * 16 + DG_LIN:]
    retseg_off = rd16(code, 24)
    skip = set(range(36, 48)) | set(range(60, 68)) | set(range(71, 79)) | set(range(94, 106)) | set(range(109, 113)) \
        | set(range(116, 120)) | set(range(123, 127)) | {retseg_off, retseg_off + 1}
    bad = 0
    for k in range(len(code)):
        if k in skip:
            continue
        if raw[k] != code[k]:
            bad += 1
            if bad < 5:
                err('hook byte %d differs' % k)
    if rd16(raw, retseg_off) != 0x2227:
        err('retseg word wrong')
    D = DG_LIN
    if (rd16(n, D + 36), rd16(n, D + 38), rd16(n, D + 40), rd16(n, D + 42), rd16(n, D + 44), rd16(n, D + 46)) != \
            (u.rip, u.rcs + BASEB, 0x09ba, 0x0da2 + BASEB, 0x09fb, 0x0da2 + BASEB):
        err('header words 36..47')
    if (rd16(n, D + 60), rd16(n, D + 62), rd16(n, D + 64), rd16(n, D + 66)) != (0x172f, 0x1948 + BASEB, 0x0ae2, 0x1948 + BASEB):
        err('header words 60..67')
    if (rd16(n, D + 71), rd16(n, D + 73), rd16(n, D + 75), rd16(n, D + 77)) != (0x1262, 0x2227 + BASEB, 0x125d, 0x2227 + BASEB):
        err('header words 71..78')
    if (rd16(n, D + 94), rd16(n, D + 96), rd16(n, D + 98), rd16(n, D + 100), rd16(n, D + 102), rd16(n, D + 104),
            rd16(n, D + 109), rd16(n, D + 111)) != (0x066a, 0x060e + BASEB, 0x00bf, 0x08a9 + BASEB, 0x12e9, 0x1f0d + BASEB, 0x04e2, 0x0972 + BASEB):
        err('header words 94..112')
    if (rd16(n, D + 116), rd16(n, D + 118)) != (0x1b1e + BASEB, 0x16de + BASEB):
        err('header words 116..119')
    # 原 image 與新 image 逐位元組
    isrel = set(u.rel)
    diffs = shifted = patch = other = 0
    sh = N * 16
    for i in range(u.img_len):
        j = i if i < DG_LIN else i + sh
        if o[i] == n[j]:
            continue
        diffs += 1
        if i in isrel:
            base = i
        elif (i - 1) in isrel:
            base = i - 1
        else:
            base = -1
        if base >= 0:
            ov = rd16(o, base)
            nj = base if base < DG_LIN else base + sh
            if ov >= DG_SEG + BASEB and rd16(n, nj) == (ov + N) & 0xffff:
                shifted += 1
                continue
        if i in PATCH_SET:
            patch += 1
        else:
            other += 1
    log('verify: N=%d  ss=%04x(orig %04x)  cs:ip=%04x:%04x' % (N, ss, u.rss, cs, ip))
    log('verify: byte differences %d = relocation shifts %d + patch bytes %d + other %d' % (diffs, shifted, patch, other))
    for a, ent, op, nb in ((P1, S1, 0x9a, 6), (P2, S2, 0xea, 6), (P3, S4B, 0x9a, 5), (P4, S3, 0x9a, 5), (P5, S17, 0x9a, 12),
                           (P6, S16, 0x9a, 13), (P7, S15, 0x9a, 13), (W1, S4C, 0x9a, 5), (W2, S4, 0x9a, 5), (W3, S4, 0x9a, 5),
                           (C1, S5, 0x9a, 5), (T1, S6, 0x9a, 5), (M1, S8, 0x9a, 5), (Q1, S10, 0x9a, 5), (L1, S23, 0x9a, 5),
                           (L2, S24, 0x9a, 5), (D1, S11, 0x9a, 5), (D2, S12, 0xea, 5), (D3, S13, 0xea, 5), (D4, S14, 0xea, 5),
                           (D6, S19, 0xea, 5), (D7, S20, 0xea, 5)):
        p = f[hdrp * 16 + a:]
        if p[0] != op or rd16(p, 1) != ent or rd16(n, a + 3) != DG_SEG + BASEB or (a + 3) not in relseen:
            err('bad far transfer at 0x%05x' % a)
        if nb > 6 and any(p[m] != 0x90 for m in range(5, nb)):
            err('missing nop at 0x%05x' % a)
    if other or errors:
        log('verify: FAILED')
        return False
    log('verify: OK')
    return True

# ------------------------------------------------------------------ 對外 API
def patch_file(src, dst, hook, force=False, verify=True, log=print):
    """src = 原版 STARTREK.EXE 路徑，dst = 輸出路徑，hook = cjk25.bin 內容 (bytes)。成功回傳輸出 bytes。"""
    u = unpack_exepack(open(src, 'rb').read())
    c = crc32(u.img)
    log('%s: unpacked image 0x%x bytes, crc32 %08x%s, entry %04x:%04x, ss:sp %04x:%04x, %d relocations' % (
        src, u.img_len, c, ' (known GOG build)' if c == KNOWN_IMAGE_CRC else '', u.rcs, u.rip, u.rss, u.rsp, len(u.rel)))
    if c != KNOWN_IMAGE_CRC:
        log('note: this is not the GOG build I verified; patch sites and code regions are still checked below.')
    check_original(u.img, force, log)
    out = build_exe(u, hook, log)
    if verify and not verify_exe(u, out, hook, log):
        raise PatchError('output failed verification')
    with open(dst, 'wb') as fo:
        fo.write(out)
    log('wrote %s (%d bytes)' % (dst, len(out)))
    return out

def main(argv):
    hookp = None; force = False; verify = True; mode = 0; args = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '-h' and i + 1 < len(argv): hookp = argv[i + 1]; i += 1
        elif a == '--force': force = True
        elif a == '--no-verify': verify = False
        elif a == '--verify': mode = 1
        elif a == '--info': mode = 2
        elif a.startswith('-') and len(a) > 1: print(__doc__); return 2
        else: args.append(a)
        i += 1
    if not args or (mode != 2 and len(args) < 2):
        print(__doc__); return 2
    try:
        if mode == 2:
            u = unpack_exepack(open(args[0], 'rb').read())
            c = crc32(u.img)
            print('%s: unpacked image 0x%x bytes, crc32 %08x%s' % (args[0], u.img_len, c, ' (known GOG build)' if c == KNOWN_IMAGE_CRC else ''))
            bad = check_original(u.img, True, print)
            print('NOT verified: %d code region(s) differ' % bad if bad else 'OK: all patch sites and code regions match the verified build')
            return 1 if bad else 0
        if not hookp:
            hookp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cjk25.bin')
        hook = open(hookp, 'rb').read()
        if mode == 1:
            u = unpack_exepack(open(args[0], 'rb').read())
            return 0 if verify_exe(u, open(args[1], 'rb').read(), hook) else 1
        patch_file(args[0], args[1], hook, force, verify)
        return 0
    except PatchError as e:
        print('ERROR:', e, file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
