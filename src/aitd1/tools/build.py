"""訳から DLL に埋め込むデータ dll/aitdjp.bin を作る。

  python tools/build.py          … 組み立てと検査（ページのあふれ・字の欠け）
  python tools/build.py --report … ページごとの行数も表示

  日本語の字は独自の 2 バイト: 前 0x80-0xAF、後 0xB0-0xFE（字の番号 = (前-0x80)*79 + (後-0xB0)）
  字の並びは translation/cmap.tsv に固定する（足すときは後ろへ）
"""
import os, re, struct, sys
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout, extract, pak

ROOT = os.path.join(HERE, '..')
T = os.path.join(ROOT, 'translation')
NL = chr(92) + 'n'
NTRAIL = 79

COLS = {'book': 17, 'letter': 15, 'notebook': 16, 'intro_l': 12, 'intro_r': 13, 'credits': 17}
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


# ---------- 本の組み立て ----------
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
        # 次の行の頭が禁則なら、この行を 1 字短くして前の字を送る
        while n > 1 and (s[n] in NOHEAD or s[n - 1] in NOTAIL):
            n -= 1
        lines.append(s[:n])
        s = s[n:]
    lines.append(s)
    return lines


def doc_bytes(cm, doc, pages_ja, en_pages, gcodes):
    kind = extract.KIND[doc]
    cols = COLS[kind]
    out = bytearray()
    for pi, txt in enumerate(pages_ja):
        if pi:
            out += b'\r\n#P'
        # 論理行: (文, 中央か, 後ろに空き)
        logical = []
        for t in (txt.split(NL) if txt else []):
            if t == '':
                if logical and not logical[-1][2]:
                    logical[-1][2] = True
                else:
                    logical.append(['', False, False])
                continue
            center = t.startswith('#C')
            body = t[2:] if center else t
            m = re.match(r'^((?:#T)*)(.*)$', body)
            indent = '　' if m.group(1) and not center else ''
            logical.append([indent + zen(m.group(2)), center, False])
        first = True
        for body, center, gap in logical:
            phys = wrap(body, cols) if body else ['']
            for k, ph in enumerate(phys):
                if not first and not (out.endswith(b'\r\n\r\n')):
                    out += b'#N'
                if center:
                    out += b'#C'
                out += enc(cm, ph)
                first = False
                last = k == len(phys) - 1
                out += b'\r\n\r\n' if (last and gap) else b'\r\n'
        for g in gcodes.get(pi, []):
            if out and not out.endswith((b'\r\n', b'#P')):
                out += b'\r\n'
            out += b'#G' + str(g).encode()
    # 終わり: 最後の改行を外して 0x1A
    while out.endswith(b'\r\n'):
        out = out[:-2]
    out += b'\x1a'
    return bytes(out)


def main():
    report = '--report' in sys.argv
    tr = load_tr()
    cm = CMap()
    problems = []

    # 0 番: 文の表
    orig0 = open(os.path.join(ROOT, 'orig', 'en1', '000.bin'), 'rb').read()

    def rep0(m):
        k = f'S{int(m.group(1)):04d}'
        ja = tr.get(k)
        if ja is None:
            problems.append(f'{k}: 訳が無い')
            return m.group(0)
        if re.fullmatch(r'[\x20-\x7e]*', ja):  # デバッグの英語はそのまま
            return m.group(1) + b':' + ja.encode('ascii')
        return m.group(1) + b':' + enc(cm, zen(ja))
    e0 = re.sub(rb'(?<=@)(\d+):([^\r\n]*)', rep0, orig0)

    entries = {0: e0}
    # 本
    en_rows = {l.split('\t')[0]: l.rstrip('\n').split('\t')[1] for l in open(os.path.join(T, 'en', 'D.tsv'), encoding='utf-8')}
    for doc, kind in sorted(extract.KIND.items()):
        if doc == 19:
            continue
        src = open(os.path.join(ROOT, 'orig', 'en1', f'{doc:03d}.bin'), 'rb').read()
        en_pages, _ = layout.simulate(src, kind)
        gcodes = layout.last_gcodes
        ids = [f'D{doc:02d}_p{i:02d}' for i in range(len(en_pages))]
        pages_ja = []
        for i in ids:
            if i not in tr:
                problems.append(f'{i}: 訳が無い')
                pages_ja.append(en_rows[i].replace(' ', ''))  # 仮
            else:
                pages_ja.append(tr[i])
        data = doc_bytes(cm, doc, pages_ja, en_pages, gcodes)
        ja_pages, over = layout.simulate(data, kind)
        if over:
            problems.append(f'D{doc:02d}: 1 行に入らない語 {over[:3]}')
        if len(ja_pages) != len(en_pages):
            # どのページがあふれたか
            problems.append(f'D{doc:02d}: ページ数 英 {len(en_pages)} / 日 {len(ja_pages)}（あふれ）')
        for pi, (pe, pj) in enumerate(zip(en_pages, ja_pages)):
            if report:
                print(f'D{doc:02d}_p{pi:02d} 行 英 {len(pe)} 日 {len(pj)}')
            if pi in gcodes and pj and pe and pj[-1][0] > pe[-1][0]:
                problems.append(f'D{doc:02d}_p{pi:02d}: 絵のページで英語より長い')
        # どのページがあふれたかを細かく: 1 ページずつ試す
        if len(ja_pages) != len(en_pages):
            for pi, txt in enumerate(pages_ja):
                one = doc_bytes(cm, doc, [txt], en_pages, {0: gcodes.get(pi, [])} if pi in gcodes else {})
                p1, _ = layout.simulate(one, kind)
                if len(p1) > 1:
                    problems.append(f'  D{doc:02d}_p{pi:02d} があふれる（{sum(len(x) for x in p1)} 行）')
        entries[doc] = data

    # スタッフ紹介: 役職の行だけ差し替え
    cr = open(os.path.join(ROOT, 'orig', 'en1', '019.bin'), 'rb').read().split(b'\r\n')
    for i, ln in enumerate(cr):
        k = f'CR{i:03d}'
        if k in tr:
            pre = re.match(rb'^((?:#P)?(?:#C|#T)*)', ln).group(1)
            cr[i] = pre + enc(cm, zen(tr[k]))
    entries[19] = b'\r\n'.join(cr)

    n = max(entries) + 1
    datas = [entries.get(i, b'') for i in range(n)]
    pakpath = os.path.join(ROOT, 'build', 'ENGLISH.PAK')
    os.makedirs(os.path.dirname(pakpath), exist_ok=True)
    pak.write_pak(pakpath, datas)
    cm.save()

    gl, missing = glyphs(cm.chars)
    if missing:
        problems.append(f'字形が無い字: {"".join(missing)}')

    # 塊
    def sec(tag, data):
        return tag + struct.pack('<I', len(data)) + data + b'\0' * ((-len(data)) % 4)
    files = b''
    pk = open(pakpath, 'rb').read()
    for name, data in [('INDARK\\ENGLISH.PAK', pk)]:
        nm = name.encode('ascii').ljust(32, b'\0')
        files += nm + struct.pack('<I', len(data)) + data + b'\0' * ((-len(data)) % 4)
    blob = b'AIJP' + struct.pack('<I', 1) + sec(b'GL12', gl) + sec(b'FILE', files)
    open(os.path.join(ROOT, 'dll', 'aitdjp.bin'), 'wb').write(blob)
    for p in problems:
        print(p)
    print(f'字 {len(cm.chars)}、データ {len(blob)} バイト、問題 {len(problems)} 件')


if __name__ == '__main__':
    main()
