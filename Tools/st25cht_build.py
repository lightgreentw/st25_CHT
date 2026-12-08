#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""st25cht_build — 星艦迷航 25 週年 (DOS) 中文化「現場產生」工具

所有遊戲內容都讀取「你自己的遊戲資料夾」；本套件只含程式、hook、翻譯檔、字型與圖片差異檔，沒有任何原版遊戲資料。
一次做完：
  1. ST25CHT.EXE      由你的 STARTREK.EXE 解開 EXEPACK、插入中文 hook、輸出新的 EXE (原版 STARTREK.EXE 不會被改動)
  2. patches\\DB.KEY、patches\\FILEnnn.DB     電腦資料庫 (中文清單與內文)，由你的原版資源 + data\\library_zh.csv 產生
  3. patches\\*.BMP   圖片 (Turbolift 面板等)，由 data\\images\\*.DLT 差異檔 + 你的原圖產生
  4. 把 data\\game\\ 裡的檔案 (ST25CHT.TRS / .CFG / .SUB、字型 *.FNT ...) 複製到遊戲資料夾
  5. 寫入安裝清單 ST25CHT_INSTALL.LOG，可用 --uninstall 還原

用法：
  st25cht_build.py [遊戲資料夾]            建置並安裝 (沒指定資料夾 = 本套件所在資料夾，找不到再試目前資料夾)
  st25cht_build.py --check [遊戲資料夾]    只檢查與試算，不寫任何檔案
  st25cht_build.py --uninstall [資料夾]    移除本工具產生的檔案，還原被取代的檔案
選項：
  --force          STARTREK.EXE 程式區段 CRC 不符時仍然繼續 (不建議)
  --reset-cfg      用套件的 ST25CHT.CFG 取代遊戲資料夾裡已有的 (預設保留你改過的設定)
  --no-exe / --no-library / --no-images / --no-files     略過該項
  --data DIR       資料資料夾 (預設：本套件的 data\\)
"""
import sys, os, io, json, time, zlib, glob, shutil, argparse, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors='replace')
    except Exception:
        pass

import st25res, st25exe, st25delta, gogext

VERSION = 'ST25CHT build 1.4 (hook v6.3)'
MANIFEST = 'ST25CHT_INSTALL.LOG'
BACKUP_DIR = 'ST25CHT_BAK'
KEEP_IF_EXISTS = {'ST25CHT.CFG'}          # 使用者會自己改的設定；已存在就不動 (除非 --reset-cfg)
GAME_FILES = ('DATA.DIR', 'DATA.RUN', 'DATA.001', 'STARTREK.EXE')
# 已核對過的 GOG 版 (只存大小與 CRC32，不含內容)；其他版本仍會逐項檢查，只是會多一行提醒
KNOWN = {'DATA.DIR': None, 'DATA.RUN': None, 'DATA.001': None}

LOG = []

def say(msg=''):
    LOG.append(msg)
    print(msg)

class Fail(Exception):
    pass

def crc32_of(b):
    return zlib.crc32(b) & 0xffffffff

def crc32_file(path):
    c = 0
    with open(path, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            c = zlib.crc32(b, c)
    return c & 0xffffffff

# ------------------------------------------------------------------ 找遊戲資料夾
def is_game_dir(d):
    return os.path.isdir(d) and all(st25res.ci(d, n) for n in GAME_FILES)

def missing_in(d):
    return [n for n in GAME_FILES if not st25res.ci(d, n)]

def resolve_game(d):
    """d 本身是遊戲資料夾就用它；否則看 d\\TREKCD (GOG 的結構)"""
    if is_game_dir(d):
        return d
    t = st25res.ci(d, 'TREKCD') if os.path.isdir(d) else None
    if t and is_game_dir(t):
        return t
    return None

def gog_default_dirs():
    out = []
    if os.name == 'nt':
        for base in (os.environ.get('SystemDrive', 'C:') + '\\', ):
            out.append(base + 'GOG Games\\Star Trek 25th Anniversary')
        for ev in ('ProgramFiles(x86)', 'ProgramFiles'):
            pf = os.environ.get(ev)
            if pf:
                out.append(os.path.join(pf, 'GOG Galaxy', 'Games', 'Star Trek 25th Anniversary'))
    return out

def find_game(arg):
    pkg = os.path.dirname(HERE)
    if arg:
        arg = os.path.abspath(os.path.expanduser(arg.strip().strip('"')))
        if not os.path.isdir(arg):
            raise Fail('找不到資料夾：%s' % arg)
        r = resolve_game(arg)
        if not r:
            raise Fail('%s 不是遊戲資料夾：缺少 %s\n(GOG 版請指定「Star Trek 25th Anniversary」安裝資料夾，或它底下的 TREKCD)' % (arg, '、'.join(missing_in(arg))))
        return r
    for d in (pkg, os.getcwd(), os.path.dirname(pkg)) + tuple(gog_default_dirs()):
        r = resolve_game(d)
        if r:
            if d in gog_default_dirs():
                say('自動找到 GOG 版安裝位置：%s' % d)
            return r
    raise Fail('沒有指定遊戲資料夾，而本套件所在資料夾與目前資料夾都沒有 %s。\n'
               '請把遊戲資料夾 (有 DATA.DIR、STARTREK.EXE 的那個；GOG 版是 Star Trek 25th Anniversary 或它底下的 TREKCD) 當作參數，'
               '或把本套件放進遊戲資料夾。' % ' / '.join(GAME_FILES))

# ------------------------------------------------------------------ 安裝清單
def load_manifest(gd):
    p = st25res.ci(gd, MANIFEST)
    if not p:
        return {'files': {}}
    try:
        m = json.loads(open(p, encoding='utf-8').read())
        m.setdefault('files', {})
        return m
    except Exception:
        say('提醒：安裝清單 %s 無法讀取，當作沒有舊的安裝紀錄' % MANIFEST)
        return {'files': {}}

def save_manifest(gd, m):
    p = os.path.join(gd, MANIFEST)
    write_atomic(p, json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True).encode('utf-8'))

def write_atomic(path, data):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    tmp = path + '.tmp~'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)

def real_path(gd, rel):
    """rel 用 '/' 分隔；已存在的檔案/資料夾沿用實際大小寫 (Linux/macOS 的小寫資料夾)；回傳 (路徑)"""
    cur = gd
    parts = rel.split('/')
    for i, part in enumerate(parts):
        hit = st25res.ci(cur, part)
        cur = hit if hit else os.path.join(cur, part)
    return cur

# ------------------------------------------------------------------ 檢查原版
def check_game(gd, force):
    say('遊戲資料夾：%s' % gd)
    for n in ('DATA.DIR', 'DATA.RUN', 'DATA.001'):
        p = st25res.ci(gd, n)
        say('  %-12s %10d bytes  CRC32 %08x' % (os.path.basename(p), os.path.getsize(p), crc32_file(p)))
    exe = st25res.ci(gd, 'STARTREK.EXE')
    try:
        u = st25exe.unpack_exepack(open(exe, 'rb').read())
    except st25exe.PatchError as e:
        raise Fail('STARTREK.EXE 無法處理：%s\n'
                   '  (它必須是原版、EXEPACK 壓縮的 STARTREK.EXE；如果你已經用別的補丁改過它，請還原成原版再試)' % e)
    c = crc32_of(bytes(u.img))
    say('  %-12s %10d bytes  解開後 CRC32 %08x%s' % (os.path.basename(exe), os.path.getsize(exe), c,
                                                    '  (已驗證的 GOG 版)' if c == st25exe.KNOWN_IMAGE_CRC else '  (不是我驗證過的 GOG 版，下面逐項檢查)'))
    try:
        bad = st25exe.check_original(u.img, force, lambda m: say(m))
    except st25exe.PatchError as e:
        raise Fail('STARTREK.EXE：%s' % e)
    if bad:
        say('  警告：%d 段程式與已驗證版本不同，因為 --force 而繼續' % bad)
    return u

# ------------------------------------------------------------------ 產生各項輸出 (全部先在記憶體)
def build_all(gd, a, data_dir):
    """→ (outputs, copies)；outputs = {相對路徑: bytes} (EXE、patches\\*)；copies = {相對路徑: bytes} (data\\game\\*)"""
    out = {}
    notes = []
    u = check_game(gd, a.force)
    hook_path = os.path.join(HERE, 'cjk25.bin')
    if not a.no_exe:
        if not os.path.isfile(hook_path):
            raise Fail('找不到 hook 檔：%s' % hook_path)
        say('')
        say('[1/5] 產生 ST25CHT.EXE')
        hook = open(hook_path, 'rb').read()
        try:
            exe = st25exe.build_exe(u, hook, lambda m: say('  ' + m))
            vlog = []
            ok = st25exe.verify_exe(u, exe, hook, lambda m: vlog.append(m))
        except st25exe.PatchError as e:
            raise Fail('產生 EXE 失敗：%s' % e)
        for m in vlog[-3:]:
            say('  ' + m)
        if not ok:
            raise Fail('ST25CHT.EXE 自我驗證失敗，不輸出。')
        out['ST25CHT.EXE'] = exe
    else:
        say('[1/5] 略過 EXE (--no-exe)')
    # 電腦資料庫
    lib = os.path.join(data_dir, 'library_zh.csv')
    if a.no_library:
        say('[2/5] 略過電腦資料庫 (--no-library)')
    elif not os.path.isfile(lib):
        say('[2/5] 沒有 data\\library_zh.csv，略過電腦資料庫')
    else:
        say('[2/5] 產生電腦資料庫 (patches\\DB.KEY、FILEnnn.DB)')
        import make_dbkey
        try:
            files, stat = make_dbkey.generate(gd, zh=lib, log=lambda m: say(m))
        except SystemExit as e:
            raise Fail('電腦資料庫：%s' % e)
        except RuntimeError as e:
            raise Fail('電腦資料庫：%s' % e)
        for n, d in files.items():
            out['patches/' + n] = d
        say('  %s；patches 共 %d 位元組' % (stat, sum(len(d) for d in files.values())))
    # 圖片
    imgs = sorted(glob.glob(os.path.join(data_dir, 'images', '*.DLT')) + glob.glob(os.path.join(data_dir, 'images', '*.dlt')))
    imgs = sorted(set(imgs))
    if a.no_images:
        say('[3/5] 略過圖片 (--no-images)')
    elif not imgs:
        say('[3/5] 沒有圖片差異檔 (data\\images\\*.DLT)，略過圖片')
    else:
        say('[3/5] 產生圖片 (patches\\*.BMP，%d 張)' % len(imgs))
        try:
            files = st25delta.apply_files(gd, imgs, None)
        except st25delta.DeltaError as e:
            raise Fail('圖片：%s' % e)
        for n, d in files.items():
            out['patches/' + n] = d
        say('  ' + ' '.join(sorted(files)))
    # 要複製的檔案
    copies = {}
    gdir = os.path.join(data_dir, 'game')
    if a.no_files:
        say('[4/5] 略過複製檔案 (--no-files)')
    elif not os.path.isdir(gdir):
        say('[4/5] 沒有 data\\game\\ 資料夾，沒有要複製的翻譯/字型檔')
    else:
        names = sorted(n for n in os.listdir(gdir) if os.path.isfile(os.path.join(gdir, n)) and not n.startswith('.') and not n.upper().startswith('README'))
        say('[4/5] 複製翻譯檔、設定與字型 (%d 個)' % len(names))
        for n in names:
            copies[n] = open(os.path.join(gdir, n), 'rb').read()
        if 'ST25CHT.TRS' not in {n.upper() for n in names}:
            say('  提醒：data\\game\\ 裡沒有 ST25CHT.TRS，遊戲內的文字翻譯不會生效')
    # GOG 專用：中文版啟動檔
    root = gogext.gog_root_of(gd)
    if a.gog and not root:
        raise Fail('--gog：%s 不是 GOG 版的資料夾結構 (應為 <GOG 資料夾>\\TREKCD，且上一層有 DOSBOX 或 dosbox_*.conf)' % gd)
    if root and not a.no_launcher and not a.no_exe:
        say('[5/5] GOG 版：產生中文版啟動檔 (原版 conf 與捷徑不動)')
        extras, notes = gogext.make_extras(gd, lambda m: say(m))
        for n in notes:
            say('  提醒：' + n)
        out.update(extras)
    return out, copies

# ------------------------------------------------------------------ 寫入
def install(gd, outputs, copies, reset_cfg, dry):
    man = load_manifest(gd)
    old = man['files']
    new = {}
    stats = dict(written=0, same=0, backed=0, kept=0)
    plan = []
    items = [(rel, data, False) for rel, data in sorted(outputs.items())]
    items += [(rel, data, rel.upper() in KEEP_IF_EXISTS and not reset_cfg) for rel, data in sorted(copies.items())]
    for rel, data, keep in items:
        dest = real_path(gd, rel)
        crc = crc32_of(data)
        entry = old.get(rel)
        exists = os.path.isfile(dest)
        if exists:
            cur = crc32_file(dest)
            if cur == crc:
                stats['same'] += 1
                if entry: new[rel] = entry          # 不是我們寫的、剛好內容相同的檔案不算我們的，解除安裝時不會刪
                plan.append(('same', rel)); continue
            if keep:
                stats['kept'] += 1
                if entry: new[rel] = entry
                plan.append(('keep', rel)); continue
            ours = entry is not None and entry.get('crc32') == cur
            backup = entry.get('backup') if entry else None
            if not ours and not backup:
                backup = BACKUP_DIR + '/' + rel.replace('../', '_up/')
                plan.append(('backup+write', rel))
            else:
                plan.append(('write', rel))
        else:
            backup = entry.get('backup') if entry else None
            plan.append(('write', rel))
        new[rel] = {'size': len(data), 'crc32': crc, 'backup': backup}
        new[rel]['_data'] = data
    if dry:
        return plan, stats
    for rel, e in sorted(new.items()):
        data = e.pop('_data', None)
        if data is None:
            continue
        dest = real_path(gd, rel)
        if os.path.isfile(dest) and e.get('backup') and not os.path.isfile(real_path(gd, e['backup'])):
            bp = os.path.join(gd, *e['backup'].split('/'))
            os.makedirs(os.path.dirname(bp), exist_ok=True)
            shutil.copy2(dest, bp)
            stats['backed'] += 1
        write_atomic(dest, data)
        stats['written'] += 1
    # 保留舊清單裡這次沒碰到的紀錄 (例如這次用了 --no-library，上次產生的 DB.KEY 仍然是我們的)
    for rel, e in old.items():
        new.setdefault(rel, e)
    if new != old or stats['written']:       # 什麼都沒變就不重寫清單 (時間戳記不要亂動)
        save_manifest(gd, {'tool': VERSION, 'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'files': new})
    return plan, stats

def uninstall(gd, force):
    man = load_manifest(gd)
    files = man.get('files', {})
    if not files:
        say('沒有找到安裝清單 (%s)，沒有東西可以移除。' % MANIFEST)
        return 0
    removed = restored = kept = 0
    npatch = sum(1 for r in files if r.startswith('patches/'))
    if npatch:
        say('  移除 patches/ 內本工具產生的 %d 個檔案' % npatch)
    for rel, e in sorted(files.items()):
        dest = real_path(gd, rel)
        if os.path.isfile(dest):
            cur = crc32_file(dest)
            if cur != e.get('crc32') and not force:
                say('  保留 %s (內容已被你改過；要連它一起刪請加 --force)' % rel)
                kept += 1
                continue
            os.remove(dest); removed += 1
            if not rel.startswith('patches/'):
                say('  移除 %s' % rel)
        bk = e.get('backup')
        if bk:
            bp = real_path(gd, bk)
            if os.path.isfile(bp):
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.move(bp, dest); restored += 1
                say('  還原 %s' % rel)
    for d in ('patches', BACKUP_DIR):
        p = real_path(gd, d)
        for root, dirs, fs in os.walk(p, topdown=False):
            if not os.listdir(root):
                os.rmdir(root)
    if kept == 0:
        os.remove(os.path.join(gd, MANIFEST)) if os.path.isfile(os.path.join(gd, MANIFEST)) else None
    say('完成：移除 %d、還原 %d、保留 %d。' % (removed, restored, kept))
    return 0

# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description='ST25CHT 中文化現場產生工具', add_help=True)
    ap.add_argument('game', nargs='?', help='遊戲資料夾')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--uninstall', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--reset-cfg', action='store_true')
    ap.add_argument('--no-exe', action='store_true')
    ap.add_argument('--no-library', action='store_true')
    ap.add_argument('--no-images', action='store_true')
    ap.add_argument('--no-files', action='store_true')
    ap.add_argument('--gog', action='store_true', help='要求 GOG 版資料夾結構，並產生中文版啟動檔')
    ap.add_argument('--no-launcher', action='store_true')
    ap.add_argument('--data', default=None)
    ap.add_argument('--version', action='store_true')
    a = ap.parse_args(argv)
    if a.version:
        print(VERSION); return 0
    data_dir = os.path.abspath(a.data) if a.data else os.path.join(os.path.dirname(HERE), 'data')
    code = 0
    gd = None
    try:
        say(VERSION)
        gd = find_game(a.game)
        if a.uninstall:
            say('遊戲資料夾：%s' % gd)
            return uninstall(gd, a.force)
        if not os.path.isdir(data_dir):
            raise Fail('找不到資料資料夾：%s' % data_dir)
        outputs, copies = build_all(gd, a, data_dir)
        say('')
        try:
            plan, stats = install(gd, outputs, copies, a.reset_cfg, a.check)
        except PermissionError as e:
            raise Fail('無法寫入遊戲資料夾 (%s)。請確認資料夾沒有唯讀、你有寫入權限。' % e)
        label = {'write': '寫入', 'same': '相同(略過)', 'keep': '保留你的現有檔', 'backup+write': '備份舊檔後寫入'}
        say('%s：' % ('試算結果 (--check，沒有寫任何檔案)' if a.check else '安裝結果'))
        grp = {}
        for act, rel in plan:
            if rel.startswith('patches/'):
                grp.setdefault(act, []).append(rel[8:])
            else:
                say('  %-14s %s' % (label[act], rel))
        for act, names in sorted(grp.items()):
            say('  %-14s patches/ 內 %d 個檔案 (%s%s)' % (label[act], len(names), ' '.join(names[:4]), ' ...' if len(names) > 4 else ''))
        if a.check:
            say('\n檢查完成，沒有問題。拿掉 --check 就會實際建置。')
        else:
            say('\n完成：寫入 %d 個、相同略過 %d 個、保留現有 %d 個、備份舊檔 %d 個。' % (stats['written'], stats['same'], stats['kept'], stats['backed']))
            if '../' + gogext.LAUNCHER in outputs:
                say('GOG 版：請雙擊 GOG 資料夾裡的 %s 來玩中文版 (GOG 原本的啟動捷徑仍然是英文原版)；要還原請執行 uninstall.bat。' % gogext.LAUNCHER)
            elif 'ST25CHT.EXE' in outputs:
                say('請用 DOSBox 執行 ST25CHT.EXE (不是 STARTREK.EXE)；要還原請執行 --uninstall。')
    except Fail as e:
        say('')
        say('錯誤：%s' % e)
        code = 1
    except Exception:
        say('')
        say('程式發生未預期的錯誤 (請把 build_log.txt 一併回報)：')
        say(traceback.format_exc())
        code = 2
    try:
        with open(os.path.join(os.path.dirname(HERE), 'build_log.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(LOG) + '\n')
    except Exception:
        pass
    return code

if __name__ == '__main__':
    sys.exit(main())
