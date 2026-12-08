#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""st25_sheets — 從「你自己的」遊戲資料夾匯出所有英文文字，做成翻譯工作表 (CSV)

這個程式只負責「匯出」：直接讀你的 DATA.DIR / DATA.RUN / DATA.001 與 STARTREK.EXE，
把對話、標籤字串、人名、地名、介面文字、數字樣板、電腦圖書館...整理成 CSV。
匯出的檔案含有遊戲原文 (英文)，只供你自己翻譯使用，請不要放進發布包、也不要上傳。
(發布包裡只放這支程式；每個玩家用自己的遊戲資料夾就能匯出自己的工作表。)

用法：
  st25_sheets.py [指令] [-g 遊戲資料夾] [-o 輸出資料夾]

  all         匯出下面全部工作表 (預設指令)
  dialogue    劇情對話：RD 劇情腳本裡 #標籤#英文 的台詞             → st25_dialogue_sheet.csv
  extra       TX / AN 文字資源裡有標籤的台詞 (艦長日誌、結尾評語…)  → st25_extra_sheet.csv
  exe         STARTREK.EXE 內建的有標籤字串                          → st25_exe_sheet.csv
  titles      人名、地名、星球/任務名稱、介面詞彙、"XXX choice N" 視窗標題 → st25_title_sheet.csv
  templates   含數字的樣板句 (%d 轉成 {1} {2})                        → st25_template_sheet.csv
  untagged    沒有語音標籤的其他英文句子 (旁白、說明、選單…)         → st25_untagged_sheet.csv
  library     電腦圖書館 (DB.KEY + 各資源內文，標題/內文工作表)       → st25_library_sheet.csv
  list        只列出各類數量，不寫檔
  (指令可以接多個，例如  dialogue titles)

選項：
  -g, --game  遊戲資料夾 (有 DATA.DIR/DATA.RUN/DATA.001/STARTREK.EXE)；省略 = 目前資料夾。
              GOG 版可直接指到 GOG 安裝資料夾 (會自動進入 TREKCD)。
  -o, --out   輸出資料夾 (預設 sheets，不存在會建立)
  --no-bom    CSV 不加 UTF-8 BOM (預設加，Excel 才能正確顯示中文)
  --force     輸出資料夾裡已有同名檔案時覆蓋 (預設不覆蓋，避免蓋掉你已經翻好的內容)

CSV 欄位 (library 除外)：source, voice_id, english, chinese, english_bytes
  source        來源：RD:劇情檔名 / TX:文字檔名 / AN:動畫檔名 / EXE / TITLE / TPL:名稱
  voice_id      語音標籤，例如 BRID\\C_007 (沒有語音的句子留空)
  english       原文 (遊戲字型的下標 2/3 字元 0x1D/0x1C 以 ₂ ₃ 表示)
  chinese       留給你填譯文
  english_bytes 原文位元組數 (譯文太長時遊戲可能放不下，可參考)
同一句 (來源+標籤+去掉多餘空白後的原文) 只出現一次，各工作表之間也不重複。

規則說明與限制：
  * dialogue/extra/exe 是機械式、完整的 (所有 #標籤#文字)。
  * titles / untagged 是「找得到的候選」：用文字的樣子 (開頭大寫、成串的名稱表…) 判斷，
    可能多出少量不是給玩家看的字串 (除錯訊息、檔名)，翻不翻都不影響遊戲；請當作清單參考。
"""
import os, re, sys, csv, argparse, collections

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import st25res, st25exe

VERSION = 'st25_sheets 1.0'
FIELDS = ['source', 'voice_id', 'english', 'chinese', 'english_bytes']
SHEETS = collections.OrderedDict([
    ('dialogue', 'st25_dialogue_sheet.csv'),
    ('extra', 'st25_extra_sheet.csv'),
    ('exe', 'st25_exe_sheet.csv'),
    ('titles', 'st25_title_sheet.csv'),
    ('templates', 'st25_template_sheet.csv'),
    ('untagged', 'st25_untagged_sheet.csv'),
    ('library', 'st25_library_sheet.csv'),
])
TEXT_TYPES = {'RDF': 'RD', 'TXT': 'TX', 'ANM': 'AN'}      # DATA.DIR 的類型 → 工作表 source 欄用的簡稱

# 標籤：BRID\C_007、VEN3\VEN3_005、LOV2\LOV2-039、sfx\spokcoff、MUD4_018
TAG = r'(?:[A-Za-z][A-Za-z0-9]*\\[A-Za-z0-9_\-]+|[A-Z][A-Z0-9]*_[A-Za-z0-9_]+)'
RE_TAGGED = re.compile(r'#(' + TAG + r')#([\x20-\x7e\x1d\x1c\r\n\t]*)\x00')           # #TAG#文字\0
RE_TAG_ONLY = re.compile(r'#' + TAG + r'#')
RE_TX_SPLIT = re.compile(r'#(' + TAG + r')#')
RE_NAME = re.compile(rb"^\*?[A-Z][A-Za-z.'-]*(?: [A-Za-z.'-]+){0,3}\*?$")
PREFIXES = ('Mr.', 'Dr.', 'Lt.', 'Capt.')


class SheetError(Exception):
    pass


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


def csvtext(s):
    return s.replace('\x1d', '₂').replace('\x1c', '₃')


def find_game_dir(gd):
    gd = gd or '.'
    for cand in (gd, os.path.join(gd, 'TREKCD')):
        if os.path.isdir(cand) and st25res.ci(cand, 'DATA.DIR') and st25res.ci(cand, 'DATA.001'):
            return cand
    # GOG 目錄大小寫不同
    try:
        for f in os.listdir(gd):
            c = os.path.join(gd, f)
            if f.lower() == 'trekcd' and os.path.isdir(c) and st25res.ci(c, 'DATA.DIR'):
                return c
    except OSError:
        pass
    raise SheetError('在 %s 找不到遊戲資料 (DATA.DIR / DATA.RUN / DATA.001)。請用 -g 指定遊戲資料夾 (GOG 版是 ...\\TREKCD)。' % os.path.abspath(gd))


class Game:
    """讀取玩家自己的遊戲資料夾；所有資料都在記憶體，不寫入遊戲資料夾"""

    def __init__(self, gd):
        self.dir = find_game_dir(gd)
        ents, self.D = st25res.entries(self.dir)
        self.entries = ents
        self._res = None
        self._exe = None

    def resources(self):
        """→ [(NAME, TYPE, bytes)] 只含 RD / TX / AN (照 DATA.DIR 的順序，同一位置的資源只取一次)"""
        if self._res is None:
            out = []; seen = set()
            for nm, ty, pos, dl in self.entries:
                if ty in TEXT_TYPES and (pos, nm) not in seen:
                    seen.add((pos, nm))
                    try:
                        out.append((nm, TEXT_TYPES[ty], bytes(st25res.get(self.D, pos, dl))))
                    except Exception:
                        pass
            self._res = out
        return self._res

    def exe(self):
        if self._exe is None:
            p = st25res.ci(self.dir, 'STARTREK.EXE')
            if not p:
                p = os.path.join(os.path.dirname(self.dir), 'STARTREK.EXE')
                if not os.path.exists(p):
                    self._exe = b''
                    return self._exe
            raw = open(p, 'rb').read()
            try:
                self._exe = bytes(st25exe.unpack_exepack(raw).img)
            except Exception:
                self._exe = raw            # 已經是解開的 EXE
        return self._exe


class Collector:
    def __init__(self):
        self.rows = collections.OrderedDict((k, []) for k in SHEETS if k != 'library')
        self.seen_pair = set()          # (source, tag, 正規化文字)
        self.seen_text = set()          # 正規化文字 (各表之間不重複)
        self.tagtext = set()            # (標籤, 正規化文字)

    def add(self, sheet, src, tag, text, key_text=True, minlen=1, cross=True):
        text = text.replace('\r', '').strip(' \n')
        if len(text) < minlen or not text:
            return False
        n = norm(text)
        if (src, tag, n) in self.seen_pair:
            return False
        if not tag and cross and n in self.seen_text:
            return False
        self.seen_pair.add((src, tag, n))
        if tag:
            self.tagtext.add((tag, n))
        if key_text:
            self.seen_text.add(n)
        self.rows[sheet].append({'source': src, 'voice_id': tag, 'english': csvtext(text), 'chinese': '', 'english_bytes': len(text)})
        return True


# ------------------------------------------------------------------ 有標籤的句子
def collect_tagged(g, col):
    for nm, ty, d in g.resources():
        s = d.decode('latin1')
        src = '%s:%s' % (ty, nm)
        if ty == 'RD':
            for m in RE_TAGGED.finditer(s):
                col.add('dialogue', src, m.group(1), m.group(2))
    # dialogue 之後才處理 TX / AN，這樣「同一標籤同一句」不重複
    for nm, ty, d in g.resources():
        if ty == 'RD':
            continue
        s = d.decode('latin1')
        src = '%s:%s' % (ty, nm)
        parts = RE_TX_SPLIT.split(s)
        for k in range(1, len(parts), 2):
            tag = parts[k]
            text = parts[k + 1].split('\x00')[0]
            text = ''.join(c for c in text if c in '\r\n\t' or 0x20 <= ord(c) < 0x7f or c in '\x1d\x1c')
            if text.replace('\r', '').strip(' \n') and (tag, norm(text)) not in col.tagtext:
                col.add('extra', src, tag, text)
    ex = g.exe().decode('latin1')
    for m in RE_TAGGED.finditer(ex):
        col.add('exe', 'EXE', m.group(1), m.group(2))


# ------------------------------------------------------------------ 人名 / 地名 / 介面詞彙
def _nul_strings(d, minlen=3):
    return [(m.start(), m.group()) for m in re.finditer(rb'[\x20-\x7e]{%d,}(?=\x00)' % minlen, d)
            if m.start() == 0 or d[m.start() - 1] == 0]


def _is_name(s):
    return bool(RE_NAME.match(s)) and len(s) <= 24 and (not s.endswith(b'.') or s.split()[0] in [p.encode() for p in PREFIXES])


def _name_runs(d, minrun):
    """連續擺在一起的「名稱樣子」的字串 (劇情檔開頭的說話者名稱表就是這樣)"""
    out = []; cur = []
    def flush():
        if len(cur) >= minrun:
            out.extend(x[1] for x in cur)
    for o, s in _nul_strings(d):
        if _is_name(s):
            if cur and cur[-1][0] + len(cur[-1][1]) + 1 == o:
                cur.append((o, s))
            else:
                flush(); cur[:] = [(o, s)]
        else:
            flush(); cur[:] = []
    flush()
    return out


def _exe_ui_names(exe):
    """EXE 資料區裡看起來是名稱/介面詞彙的字串：首字大寫、每個字都大寫開頭 (of/the...除外)，不是全大寫的代號"""
    out = []
    small = {'of', 'the', 'and', 'a', 'to', 'in', 'on'}
    for o, s in _nul_strings(exe):
        if o < len(exe) // 2:
            continue
        t = s.decode('latin1')
        if not re.match(r"^[A-Z][A-Za-z.' -]{2,29}$", t) or t.endswith('.') or t.endswith(' '):
            continue
        if re.match(r'^[A-Z]{2,8}$', t) or not re.search('[AEIOUaeiou]', t):
            continue
        words = t.split(' ')
        if len(words) > 2 and any(w[0].islower() and w not in small for w in words):
            continue
        if words[0][0].islower():
            continue
        out.append(t)
    return out


def collect_titles(g, col):
    names = collections.OrderedDict()
    for nm, ty, d in g.resources():
        if ty in ('RD', 'AN'):
            for s in _name_runs(d, 2):
                names.setdefault(s.decode('latin1'), '%s:%s' % (ty, nm))
    exe = g.exe()
    for s in _name_runs(exe, 2):
        names.setdefault(s.decode('latin1'), 'EXE')
    for s in _exe_ui_names(exe):
        names.setdefault(s, 'EXE')
    # 去掉 *星號* 的版本也要有 (遊戲拿來當視窗標題)
    for s in list(names):
        if s.startswith('*') and s.endswith('*') and len(s) > 2:
            names.setdefault(s[1:-1], names[s])
    # "<名稱> choice N"：EXE 裡 " choice %d" 後面接的那串說話者 + 艦長稱呼 + 電腦
    choice = []
    k = exe.find(b' choice %d\x00')
    if k >= 0:
        p = k + len(b' choice %d\x00')
        while True:
            e = exe.find(b'\x00', p)
            s = exe[p:e]
            if not re.match(rb'^[A-Z][A-Za-z. ]+$', s) or s in (b'Lt', b'Ensign'):
                break
            choice.append(s.decode('latin1')); p = e + 1
    for extra in ('Captain Kirk', 'Computer', "Ship's Computer", 'computer'):
        if extra in names or extra in ('Computer', "Ship's Computer", 'computer'):
            choice.append(extra)
    for nm in sorted(names):
        col.add('titles', 'TITLE', '', nm, minlen=2, cross=False)
    for c in dict.fromkeys(choice):
        col.add('titles', 'TITLE', '', c, cross=False)
    seen = set()
    for c in choice:
        if c in seen:
            continue
        seen.add(c)
        for i in range(1, 9):
            col.add('titles', 'TITLE', '', '%s choice %d' % (c, i), cross=False)


# ------------------------------------------------------------------ 數字樣板 (%d)
def collect_templates(g, col):
    for nm, ty, d in g.resources():
        if ty != 'TX':
            continue
        for m in re.finditer(rb'[\x20-\x7e\r\n]*%d[\x20-\x7e\r\n]*', d):
            s = m.group().decode('latin1')
            s = re.sub(r'^#[^#]*#', '', s)
            s = s.replace('\r', '').strip(' \n')
            i = [0]
            def num(_):
                i[0] += 1
                return '{%d}' % i[0]
            s = s.replace('%%', '\0')
            s = re.sub(r'%d', num, s).replace('\0', '%')
            if len(s) >= 6:
                col.add('templates', 'TPL:%s' % nm, '', s)


# ------------------------------------------------------------------ 沒有語音標籤的句子
BAD = re.compile(r'(error|Error)|should be done|Do wrapup|should beam back|^O[,-] ')
BAD2 = re.compile(r'(?i)\berror\b|should be done|Do wrapup|should beam|^\W*put anim|%d|%s')


def collect_untagged(g, col):
    # 1. 一般英文句子 (TX / RD / AN 裡連續的可顯示字元)
    for nm, ty, d in g.resources():
        if ty == 'TX' and nm == 'DB':
            continue                                     # 舊的文字版圖書館，遊戲不用 (圖書館請用 library)
        s = d.decode('latin1')
        for m in re.finditer(r'[\x20-\x7e\r\n]{6,}', s):
            t = m.group(0)
            if RE_TAG_ONLY.match(t):
                continue
            if RE_TAG_ONLY.search(t):
                t = RE_TAG_ONLY.split(t)[0]
            t = t.replace('\r', '').strip(' \n')
            if len(t) < 6 or ' ' not in t or not re.search(r'[A-Za-z]{3}', t):
                continue
            if not (t[0].isupper() or t[0] in '"\'('):
                continue
            if '#' in t or '\\' in t:
                continue
            if re.match(r'[A-Z][A-Z][a-z]', t) and not t.startswith(('TV', 'UF')):
                t = t[1:]                                # RD 腳本裡句子前面黏著的 1 個控制位元組
            if BAD.search(t) or '%d' in t:
                continue
            col.add('untagged', '%s:%s' % (ty, nm), '', t)
    # 2. 腳本裡 "eb LEN 句子 00" (jmp 跳過行內字串)：LEN = 句長+1 剛好是可顯示字元；也包含含下標 2/3 的句子
    for nm, ty, d in g.resources():
        s = d.decode('latin1')
        for m in re.finditer(r'([\x20-\x7e\x1d\x1c\r\n]{4,})\x00', s):
            run = m.group(1)
            if RE_TAG_ONLY.search(run):
                continue
            if ord(run[0]) == len(run):
                run = run[1:]
            if '#' in run or '\\' in run:
                continue
            run = run.strip(' ')
            if not run or not (run[0].isupper() or run[0] in '"\'(*'):
                continue
            if ty == 'AN' and ' ' not in run:
                continue                                 # AN 裡的動畫檔名
            if ' ' not in run and not re.search(r'[a-z]{4}', run):
                continue
            t = run.replace('\r', '').strip(' \n')
            if len(t) < 4 or not re.search(r'[A-Za-z]{3}', t) or BAD2.search(t):
                continue
            col.add('untagged', '%s:%s' % (ty, nm), '', t)


def collect_all(g, only=None):
    col = Collector()
    collect_tagged(g, col)
    collect_titles(g, col)
    collect_templates(g, col)
    collect_untagged(g, col)
    return col


# ------------------------------------------------------------------ 寫檔
def write_sheet(path, rows, bom=True):
    with open(path, 'w', encoding='utf-8-sig' if bom else 'utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def export_library(g, path, bom=True):
    import make_dbkey
    orig = make_dbkey.Orig(g.dir)
    make_dbkey.export_sheet(orig, path)
    if not bom:
        b = open(path, 'rb').read()
        if b.startswith(b'\xef\xbb\xbf'):
            open(path, 'wb').write(b[3:])
    return len(make_dbkey.RES_NAMES)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='st25_sheets.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmds', nargs='*', metavar='指令', help='all / dialogue / extra / exe / titles / templates / untagged / library / list')
    ap.add_argument('-g', '--game', default='.')
    ap.add_argument('-o', '--out', default='sheets')
    ap.add_argument('--no-bom', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--version', action='version', version=VERSION)
    a = ap.parse_args(argv)
    cmds = a.cmds or ['all']
    for c in cmds:
        if c not in list(SHEETS) + ['all', 'list']:
            ap.error('不認識的指令：%s' % c)
    try:
        g = Game(a.game)
    except SheetError as e:
        sys.exit('錯誤：%s' % e)
    except Exception as e:
        sys.exit('錯誤：讀取遊戲資料失敗：%s' % e)
    print('遊戲資料夾：%s' % os.path.abspath(g.dir))
    want = list(SHEETS) if 'all' in cmds else [c for c in SHEETS if c in cmds]
    col = collect_all(g)
    if 'list' in cmds:
        for k in col.rows:
            print('  %-10s %5d 句' % (k, len(col.rows[k])))
        print('  %-10s %5d 個資源 (用 library 匯出)' % ('library', sum(1 for e in g.entries if e[1] == 'DB')))
        if len(cmds) == 1:
            return 0
    os.makedirs(a.out, exist_ok=True)
    wrote = 0
    for k in want:
        path = os.path.join(a.out, SHEETS[k])
        if os.path.exists(path) and not a.force:
            print('略過 %s (已存在；要覆蓋請加 --force)' % path)
            continue
        if k == 'library':
            n = export_library(g, path, not a.no_bom)
            print('已輸出 %s：%d 個圖書館資源 (欄位為 resource,voice_id,title_en,title_zh,body_en,body_zh,check)' % (path, n))
        else:
            write_sheet(path, col.rows[k], not a.no_bom)
            print('已輸出 %s：%d 列' % (path, len(col.rows[k])))
        wrote += 1
    print('完成。匯出的 CSV 含遊戲原文，請只自己使用，不要放進發布包。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
