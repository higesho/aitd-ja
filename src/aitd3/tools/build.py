"""訳から DLL に埋め込むデータ dll/aitd3jp.bin を作る（Alone in the Dark 3）。

  python tools/build.py          … 組み立てと検査（場面の枠のあふれ・字の欠け）
  python tools/build.py --report … 書類ごとのページ数も表示

  日本語の字は独自の 2 バイト: 前 0x80-0xAF、後 0xB0-0xFE（字の番号 = (前-0x80)*79 + (後-0xB0)）
  字の並びは translation/cmap.tsv に固定する（足すときは後ろへ）
  行の頭には #C（中央）か #N（何もしない符号）を置く。改行の次が # だと、その行は左右揃えをせずに終わる
"""
import os, re, struct, sys, math
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout, extract, pak, make_batches

ROOT = os.path.join(HERE, '..')
T = os.path.join(ROOT, 'translation')
NL = chr(92) + 'n'
NTRAIL = 79
# 行頭に来てはいけない字・行末に来てはいけない字
NOHEAD = set('、。，．・：；？！ー―…‥）」』】〕〉》’”ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ々〜')
NOTAIL = set('（「『【〔〈《‘“')


def load_tr():
    """translation/out と fix（後勝ち）の id → 日本語"""
    tr = {}
    for d in ('out', 'fix'):
        p = os.path.join(T, d)
        if not os.path.isdir(p):
            continue
        for fn in sorted(os.listdir(p)):
            if not fn.endswith('.tsv'):
                continue
            for l in open(os.path.join(p, fn), encoding='utf-8'):
                l = l.rstrip('\n')
                if not l or l.startswith('#') or '\t' not in l:
                    continue
                k, v = l.split('\t', 1)
                tr[k] = v
    up = os.path.join(T, 'unify.tsv')
    if os.path.exists(up):
        pairs = [l.rstrip('\n').split('\t') for l in open(up, encoding='utf-8') if l.strip() and not l.startswith('#')]
        for k in tr:
            for a, b in pairs:
                tr[k] = tr[k].replace(a, b)
    return tr


def zen(s):
    """半角の英数字・記号を全角に（空白は全角空白）"""
    out = []
    s = s.replace('®', '(C)').replace('©', '(C)').replace('é', 'e').replace('É', 'E')
    for ch in s:
        o = ord(ch)
        if ch == '-':
            out.append('―')
        elif ch == '~':
            out.append('〜')
        elif ch == ' ':
            out.append('　')
        elif 0x21 <= o <= 0x7e:
            out.append(chr(o + 0xfee0))
        else:
            out.append(ch)
    return ''.join(out).replace('＂', '”').replace('＇', '’').replace('－', '−').replace('～', '〜')


# ---------- 字の割り当てと字形 ----------
class CMap:
    def __init__(self):
        self.path = os.path.join(T, 'cmap.tsv')
        self.chars = []
        if os.path.exists(self.path):
            for l in open(self.path, encoding='utf-8'):
                l = l.rstrip('\n')
                if l:
                    self.chars.append(l.split('\t')[1])
        self.idx = {c: i for i, c in enumerate(self.chars)}

    def code(self, ch):
        if ch not in self.idx:
            self.idx[ch] = len(self.chars)
            self.chars.append(ch)
        i = self.idx[ch]
        if i >= 48 * NTRAIL:
            raise ValueError('字が多すぎる')
        return bytes([0x80 + i // NTRAIL, 0xB0 + i % NTRAIL])

    def save(self):
        with open(self.path, 'w', encoding='utf-8', newline='\n') as f:
            for i, c in enumerate(self.chars):
                f.write(f'{i}\t{c}\n')


def load_bdf(path):
    g = {}
    cur = None
    rows = None
    for l in open(path, encoding='latin1'):
        l = l.strip()
        if l.startswith('ENCODING'):
            cur = int(l.split()[1])
        elif l == 'BITMAP':
            rows = []
        elif l == 'ENDCHAR':
            g[cur] = rows
            rows = None
        elif rows is not None:
            rows.append(int(l, 16))
    return g


def glyphs(chars):
    bdf = load_bdf(os.path.join(ROOT, 'font', 'shnmk12.bdf'))
    out = bytearray()
    missing = []
    for ch in chars:
        try:
            e = ch.encode('euc_jp')
        except UnicodeEncodeError:
            e = b''
        rows = None
        if len(e) == 2:
            jis = ((e[0] & 0x7f) << 8) | (e[1] & 0x7f)
            rows = bdf.get(jis)
        if rows is None:
            missing.append(ch)
            rows = [0xfff0] * 12
        for r in range(12):
            v = rows[r] if r < len(rows) else 0
            out += struct.pack('<H', v & 0xffff)
    return bytes(out), missing


# ---------- 書類の組み立て ----------
def enc(cm, s):
    out = bytearray()
    for ch in s:
        out += cm.code(ch)
    return bytes(out)


def wrap(text, cols):
    """全角 cols 字で折る（行頭・行末の禁則。ぶら下げはしない）"""
    lines = []
    s = text
    while len(s) > cols:
        n = cols
        while n > 1 and (s[n] in NOHEAD or s[n - 1] in NOTAIL):
            n -= 1
        lines.append(s[:n])
        s = s[n:]
    lines.append(s)
    return lines


BREAK_AFTER = set('、。…！？」』')


def wrap_center(text, cols):
    """中央の行: 行数が増えないなら、句読点の後ろで折る"""
    plain = wrap(text, cols)
    if len(plain) == 1:
        return plain
    lines = []
    s = text
    while len(s) > cols:
        n = cols
        while n > 1 and (s[n] in NOHEAD or s[n - 1] in NOTAIL):
            n -= 1
        for m in range(n, cols // 3, -1):
            if s[m - 1] in BREAK_AFTER and s[m] not in NOHEAD:
                n = m
                break
        lines.append(s[:n])
        s = s[n:]
    lines.append(s)
    return lines if len(lines) == len(plain) else plain


def pre_width(pre):
    """欄の頭（#T と空白）の測る幅: #T は空白 4 つ（2×4）+3、空白 1 つは空の語で 3"""
    return pre.count('#T') * 11 + pre.count(' ') * 3


def col_widths(raw_lines):
    """英語の欄（頭の寄せ方）ごとの、いちばん長い行の測る幅"""
    res = {}
    for ln in raw_lines:
        m = re.match(rb'^((?:#[A-Z])*)( *)(.*?)\s*$', ln)
        pre = m.group(1).replace(b'#L', b'') + m.group(2)
        if m.group(3):
            w = sum(layout.strw(x) + len(x) + 3 for x in m.group(3).split(b" ") if x)  # 描くときは字の間 1
            res[pre] = max(res.get(pre, 0), w)
    return res


def phys_pages(pages_ja, kind, en_secs, en_raws=None):
    """訳のページ（論理行の文）の並び → ページごとの物理行 [(文, 中央か, 後ろに空き, 頭の bytes)]
    en_secs: 英語の同じページの論理行（extract.parse の結果）。欄の寄せ方を行ごとに引き継ぐ"""
    sx, top, ex, bottom = layout.box(kind)
    maxw = ex - sx + 4
    res = []
    for pg, (txt, en) in enumerate(zip(pages_ja, en_secs)):
        cw = col_widths(en_raws[pg]) if en_raws else {}
        en_lines = [x for x in en]  # None は空行
        logical = []
        segs = txt.split(NL) if txt else []
        for i, t in enumerate(segs):
            src = en_lines[i] if i < len(en_lines) else None
            if t == '':
                if logical and not logical[-1][2]:
                    logical[-1][2] = True
                else:
                    logical.append(['', False, False, b''])
                continue
            center = t.startswith('#C')
            body = t[2:] if center else t
            m = re.match(r'^((?:#T)*)(.*)$', body)
            pre = b''
            if src and src['pre'] not in ('', '#T') and not center:
                pre = src['pre'].encode('ascii')
                text = m.group(2)
            else:
                text = ('　' if m.group(1) and not center else '') + m.group(2)
            if re.fullmatch(r'[-*.]+', text):
                logical.append([text, center, False, pre, True])  # 飾りの行は英字のまま
                continue
            logical.append([zen(text), center, False, pre])
        lines = []
        for item in logical:
            body, center, gap, pre = item[:4]
            if len(item) > 4:
                lines.append((body, center, gap, pre, True))
                continue
            cols = (maxw - pre_width(pre.decode('ascii')) - 3) // 12
            if pre and pre in cw:  # 絵の横の欄は、英語の欄の幅（＋1 字）まで
                cols = min(cols, max(6, round(cw[pre] / 12) + 1))
            phys = (wrap_center(body, cols) if center else wrap(body, cols)) if body else ['']
            for k, ph in enumerate(phys):
                lines.append((ph, center, gap and k == len(phys) - 1, pre, False))
        res.append(lines)
    return res


def emit(cm, pages, prefixes=None):
    """物理行のページ → 書類の bytes（0x1A で終わる）"""
    out = bytearray()
    for pi, lines in enumerate(pages):
        if pi:
            out += b'\r\n#P'
        if prefixes and prefixes[pi]:
            out += prefixes[pi]
        for ph, center, gap, pre, ascii_ in lines:
            out += b'#C' if center else b'#N'
            out += pre
            out += ph.encode('ascii') if ascii_ else enc(cm, ph)
            out += b'\r\n\r\n' if gap else b'\r\n'
    while out.endswith(b'\r\n'):
        out = out[:-2]
    out += b'\x1a'
    return bytes(out)


def raw_prefix(sec_lines):
    """英語の区切りの頭の空行（#L だけの行も含む）を、同じ数の改行にする"""
    n = 0
    for ln in sec_lines:
        if re.fullmatch(rb'(#L)?\s*', ln):
            n += 1
        else:
            break
    return b'\r\n' * n


def main():
    report = '--report' in sys.argv
    tr = load_tr()
    cm = CMap()
    problems = []

    orig0 = extract.raw(0)

    def rep0(m):
        k = f'S{int(m.group(1)):04d}'
        ja = tr.get(k)
        if ja is None:
            problems.append(f'{k}: 訳が無い')
            return m.group(0)
        if re.fullmatch(r'[\x20-\x7e]*', ja):  # 数字・空はそのまま
            return m.group(1) + b':' + ja.encode('ascii')
        return m.group(1) + b':' + enc(cm, zen(ja))
    e0 = re.sub(rb'(?<=@)(\d+):([^\r\n]*)', rep0, orig0)

    entries = {0: e0}
    for n, kind in sorted(extract.KIND.items()):
        raws = extract.raw_sections(n)
        secs = [extract.parse(s) for s in raws]
        pages_ja, prefixes, ens, ers = [], [], [], []
        for si, s in enumerate(secs):
            if not s:
                continue
            k = f'D{n:02d}_s{si:02d}'
            if k not in tr:
                problems.append(f'{k}: 訳が無い')
                pages_ja.append(extract.esc(extract.show(s)).replace(' ', ''))  # 仮
            else:
                pages_ja.append(tr[k])
            prefixes.append(raw_prefix(raws[si]))
            ens.append(s)
            ers.append(raws[si])
        if not pages_ja:
            continue
        pages = phys_pages(pages_ja, kind, ens, ers)
        data = emit(cm, pages, prefixes)
        sim, over = layout.simulate(data, kind)
        if over:
            problems.append(f'D{n:02d}: 1 行に入らない語 {over[:3]}')
        en_sim, _ = layout.simulate(extract.raw(n), kind)
        if extract.is_x(kind) and len(sim) > len(en_sim):
            problems.append(f'D{n:02d}: 場面の枠からあふれる（ページ 英 {len(en_sim)} / 日 {len(sim)}）')
        if report:
            print(f'D{n:02d} {kind}: ページ 英 {len(en_sim)} / 日 {len(sim)}  行 {[len(p) for p in sim]}')
        entries[n] = data

    n = max(entries) + 1
    datas = [entries.get(i, extract.raw(i)) for i in range(n)]
    pakpath = os.path.join(ROOT, 'build', 'ENGLISH.PAK')
    os.makedirs(os.path.dirname(pakpath), exist_ok=True)
    pak.write_pak(pakpath, datas)
    cm.save()

    gl, missing = glyphs(cm.chars)
    if missing:
        problems.append(f'字形が無い字: {"".join(missing)}')

    def sec(tag, data):
        return tag + struct.pack('<I', len(data)) + data + b'\0' * ((-len(data)) % 4)
    files = b''
    pk = open(pakpath, 'rb').read()
    import an43
    an43.main()  # 最初の場面の見出しの絵
    an = open(os.path.join(ROOT, 'build', 'INDARK3', 'AN43.PAK'), 'rb').read()
    import ress
    ress.main()  # 「THE DAY AFTER」の絵
    rs = open(os.path.join(ROOT, 'build', 'INDARK3', 'ITD_RESS.PAK'), 'rb').read()
    for name, data in [('INDARK3\\ENGLISH.PAK', pk), ('INDARK3\\AN43.PAK', an), ('INDARK3\\ITD_RESS.PAK', rs)]:
        nm = name.encode('ascii').ljust(32, b'\0')
        files += nm + struct.pack('<I', len(data)) + data + b'\0' * ((-len(data)) % 4)
    blob = b'AIJP' + struct.pack('<I', 1) + sec(b'GL12', gl) + sec(b'FILE', files)
    open(os.path.join(ROOT, 'dll', 'aitd3jp.bin'), 'wb').write(blob)
    for p in problems:
        print(p)
    print(f'字 {len(cm.chars)}、データ {len(blob)} バイト、問題 {len(problems)} 件')


if __name__ == '__main__':
    main()
