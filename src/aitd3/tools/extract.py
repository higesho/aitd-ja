"""英文を translation/en/ に書き出す（Alone in the Dark 3）。

  S.tsv … ENGLISH.PAK の 0 番（@番号:文）。id = S番号
  D.tsv … 書類を #P で区切った 1 区切り = 1 行。id = D番号_s区切り
          文の中: 「\n」 は行の終わり、「\n\n」 は空行（半行の空き）、行頭の #C は中央、#T は字下げ

  #L は何もしない符号（行の頭に置いて、前の行と分ける）。英語の 1 行ずつの #L は、文がつながるなら 1 つにまとめる
  #T を 2 つ以上、または #T と空白で右に寄せた欄（絵の横の欄）は、訳には印を付けず、組み立てで行ごとに同じ寄せ方を付ける
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
NL = chr(92) + 'n'

# ENGLISH.PAK の番号 → 出し方（LISTLIFE の READ 0x21 の種類 / 0x62 の枠）
KIND = {1: 'x0_120_319_199', 2: 'book', 3: 'x0_10_319_199', 4: 'x0_10_319_199', 5: 'x0_0_319_199',
        6: 'x0_50_319_199', 7: 'x0_65_319_199', 8: 'x0_10_319_199', 9: 'book', 10: 'book', 11: 'letter',
        12: 'x0_160_319_199', 13: 'x0_160_319_199', 14: 'x0_50_319_150', 15: 'book', 16: 'letter',
        17: 'book', 18: 'book', 19: 'book', 21: 'x0_99_319_199', 22: 'x130_20_319_199',
        23: 'x130_20_319_199', 24: 'x0_108_319_199', 25: 'x0_108_319_199', 26: 'x0_108_319_199',
        37: 'x0_95_319_199', 38: 'x60_50_319_199', 47: 'x20_80_319_120'}
for _i in list(range(27, 37)) + list(range(39, 47)):
    KIND[_i] = 'x0_170_319_199'
PIECES = {}


def is_x(kind):
    return kind.startswith('x')


def dec(b):
    return b.decode('cp850')


def esc(s):
    return s.replace('\t', ' ').replace('\n', NL)


def raw(n):
    return open(os.path.join(ROOT, 'orig', 'en', f'{n:03d}.bin'), 'rb').read()


END = re.compile(r'[.!?:]["\']?$')


def parse(sec):
    """1 区切りの生の行 → 論理行 [{'t': 文, 'c': 中央か, 'pre': 寄せ方（'' / '#T' / 欄の生の頭）}] と空行 None"""
    out = []
    for ln in sec:
        s = dec(ln)
        m = re.match(r'^((?:#[A-Z])*)( *)(.*?)\s*$', s)
        codes, sp, body = m.group(1), m.group(2), m.group(3)
        if body == '':
            if out and out[-1] is not None:
                out.append(None)
            elif not out:
                out.append(None)
            continue
        center = '#C' in codes
        nt = codes.count('#T')
        if center:
            pre = ''
        elif nt >= 2 or (nt >= 1 and sp):
            pre = codes.replace('#L', '') + sp
        elif nt == 1:
            pre = '#T'
        else:
            pre = ''
        prev = out[-1] if out else None
        merge = False
        if prev is not None and not center and not prev['c']:
            if not codes:
                merge = True  # 改行の次が普通の字なら、元のゲームでも同じ行の続き
            elif pre != '#T' and prev['pre'] == pre and set(re.findall(r'#[A-Z]', codes)) <= {'#L', '#T'}:
                merge = not END.search(prev['t']) or body[:1].islower()
        elif prev is not None and center and prev['c']:
            merge = body != body.upper() and not re.search(r'[.!?:*"0-9]$', prev['t'])
        if merge and re.fullmatch(r'[-*. ]+', body + prev['t']):
            merge = False
        if merge:
            prev['t'] += ' ' + body
        else:
            out.append({'t': body, 'c': center, 'pre': pre})
    while out and out[-1] is None:
        out.pop()
    while out and out[0] is None:
        out.pop(0)
    return out


def show(lines):
    """論理行 → 訳す人に見せる文（\\n 区切り）"""
    res = []
    for x in lines:
        if x is None:
            res.append('')
        elif x['c']:
            res.append('#C' + x['t'])
        elif x['pre'] == '#T':
            res.append('#T' + x['t'])
        else:
            res.append(x['t'])
    return '\n'.join(res)


def raw_sections(n):
    d = raw(n).split(b'\x1a')[0].rstrip(b'\r\n')
    lines = d.split(b'\r\n')
    secs, cur = [], []
    for ln in lines:
        while ln.startswith(b'#P'):
            secs.append(cur)
            cur = []
            ln = ln[2:]
        cur.append(ln)
    secs.append(cur)
    return secs


def sections(n):
    """書類 n を #P で区切った論理行の並び"""
    return [parse(s) for s in raw_sections(n)]


def main():
    os.makedirs(os.path.join(ROOT, 'translation', 'en'), exist_ok=True)
    t = raw(0)
    with open(os.path.join(ROOT, 'translation', 'en', 'S.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for m in re.finditer(rb'@(\d+):([^\r\n]*)', t):
            f.write(f'S{int(m.group(1)):04d}\t{esc(dec(m.group(2)))}\n')
    with open(os.path.join(ROOT, 'translation', 'en', 'D.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for n in sorted(KIND):
            for k, s in enumerate(sections(n)):
                if s:
                    f.write(f'D{n:02d}_s{k:02d}\t{esc(show(s))}\n')


if __name__ == '__main__':
    main()
