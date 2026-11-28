"""英文を translation/en/ に書き出す（Alone in the Dark 2）。

  S.tsv … ENGLISH.PAK の 0 番（@番号:文）。id = S番号（同じ番号が続くときは S1099_00 のように並び順を足す）
  D.tsv … 本・手紙（#P で区切った 1 区切り = 1 行、id = D番号_s区切り）と、物語の字幕・電報（1 件 = 1 行、id = D番号）
          文の中: 「\n」 は行の終わり、「\n\n」 は空行（半行の空き）、行頭の #C は中央、#T は字下げ

  破れた紙の左右（2・5 は 3 の、40・47 は 41 の切れ端）は訳さず、組み立てるときに全体の訳から作る
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
NL = chr(92) + 'n'

# ENGLISH.PAK の番号 → 出し方（LISTLIFE の READ 0x21 / 0x62 から）
KIND = {1: 'book', 3: 'letter', 22: 'book', 23: 'book', 24: 'book', 37: 'book', 38: 'letter', 39: 'letter',
        41: 'book', 42: 'letter', 43: 'book', 44: 'book', 46: 'book', 48: 'book',
        4: 'cap_b', 45: 'full', 26: 'cap_b4'}
for _i in range(6, 22):
    KIND[_i] = 'cap_a'
for _i in list(range(25, 26)) + list(range(27, 37)):
    KIND[_i] = 'cap_b'
# 切れ端: 番号 → (元の書類, 左か右, 出し方)
PIECES = {2: (3, 'L', 'letter'), 5: (3, 'R', 'letter'), 40: (41, 'L', 'book'), 47: (41, 'R', 'book')}
CAPTION = ('cap_a', 'cap_b', 'cap_b4', 'full')


def dec(b):
    return b.decode('cp850')


def esc(s):
    return s.replace('\t', ' ').replace('\n', NL)


def raw(n):
    return open(os.path.join(ROOT, 'orig', 'en', f'{n:03d}.bin'), 'rb').read()


def logical(sec):
    """1 区切りの生の行（bytes の並び）を、論理行の文（\\n 区切り、空行は空）にする"""
    out = []       # 論理行（str）。'' は空行
    cont = False   # 前の行の続きにできるか
    for ln in sec:
        s = dec(ln)
        if s == '':
            out.append('')
            cont = False
            continue
        m = re.match(r'^((?:#[A-Z])*)(.*)$', s)
        codes, body = m.group(1), m.group(2)
        pre = ''
        if '#C' in codes:
            pre = '#C'
        elif '#T' in codes:
            pre = '#T'
        if not codes and cont and out:
            out[-1] += ' ' + body
        elif (pre == '#C' and out and out[-1].startswith('#C') and body != body.upper()
              and not re.search(r'[.!?:*"]$', out[-1])):
            out[-1] += ' ' + body  # 中央の文が行をまたぐときは 1 つにまとめる（日本語は組み立てで折る）
        else:
            out.append(pre + body)
        cont = '#C' not in codes  # 中央の行は 1 行ずつ
    # 先頭・末尾の空行は数えない（頭の空きは組み立てで元のまま足す）
    while out and out[-1] == '':
        out.pop()
    while out and out[0] == '':
        out.pop(0)
    return '\n'.join(out)


def sections(n):
    """書類 n を #P で区切った論理行の文の並び"""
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
    return [logical(s) for s in secs]


def main():
    os.makedirs(os.path.join(ROOT, 'translation', 'en'), exist_ok=True)
    t = raw(0)
    seen = {}
    with open(os.path.join(ROOT, 'translation', 'en', 'S.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for m in re.finditer(rb'@(\d+):([^\r\n]*)', t):
            k = int(m.group(1))
            if k == 1099:
                i = seen.get(k, 0)
                seen[k] = i + 1
                key = f'S{k:04d}_{i:02d}'
            else:
                key = f'S{k:04d}'
            f.write(f'{key}\t{esc(dec(m.group(2)))}\n')
    with open(os.path.join(ROOT, 'translation', 'en', 'D.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for n in sorted(KIND):
            if KIND[n] in CAPTION:
                txt = '\n'.join(x for x in sections(n) if x)
                f.write(f'D{n:02d}\t{esc(txt)}\n')
                continue
            for k, s in enumerate(sections(n)):
                if s:
                    f.write(f'D{n:02d}_s{k:02d}\t{esc(s)}\n')


if __name__ == '__main__':
    main()
