"""訳の検査: python tools/check_ja.py <組>（例: D01, S01）。問題を表示し、最後に件数"""
import os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(HERE, '..', 'translation')
NL = chr(92) + 'n'
DEBUG = {f'S{n:04d}' for n in range(520, 525)}
sys.path.insert(0, HERE)
import extract, make_batches, layout, math


def load(path):
    d = {}
    if not os.path.exists(path):
        return d
    for l in open(path, encoding='utf-8'):
        l = l.rstrip('\n')
        if not l or l.startswith('#'):
            continue
        p = l.split('\t')
        d[p[0]] = p
    return d


def check(name):
    src = load(os.path.join(T, 'work', name + '.tsv'))
    out = load(os.path.join(T, 'out', name + '.tsv'))
    bad = []
    for i, r in src.items():
        en = r[-1]
        if i not in out:
            bad.append(f'{i}: 訳が無い'); continue
        if len(out[i]) != 2:
            bad.append(f'{i}: 列の数が {len(out[i])}（id<TAB>日本語 の 2 列に）'); continue
        ja = out[i][1]
        if i in DEBUG:
            continue
        if not ja.strip() and en.strip():
            bad.append(f'{i}: 空')
        for mk in ('#C', '#T', NL):
            if en.count(mk) != ja.count(mk):
                bad.append(f'{i}: 印 {mk} の数が違う（英 {en.count(mk)}、日 {ja.count(mk)}）')
        body = ja.replace('#C', '').replace('#T', '').replace(NL, '')
        if re.search(r'[A-Za-z]', body):
            bad.append(f'{i}: 英字が残っている: {re.findall(r"[A-Za-z]+", body)[:5]}')
        if re.search(r'[ \t]', body):
            bad.append(f'{i}: 空白がある')
        if re.search(r'[\uff61-\uff9f]', body):
            bad.append(f'{i}: 半角カナ')
        if '"' in body:
            bad.append(f'{i}: " が残っている（「」に）')
        if i.startswith('D'):
            lim = int(r[1])
            n = len(body)
            if n > lim:
                bad.append(f'{i}: 長すぎる（{n} 字、上限 {lim}）')
            kind = extract.KIND[int(i[1:3])]
            if extract.is_x(kind):
                c, rr = layout.cols_rows(kind)
                segs = ja.split(NL)
                used = sum(max(1, math.ceil(len(x.replace('#C', '').replace('#T', '')) / c)) for x in segs if x)
                used += 0.5 * sum(1 for x in segs if not x)
                if used > rr:
                    bad.append(f'{i}: 場面の枠に入らない（およそ {used:g} 行、{rr} 行まで、1 行 {c} 字）。短くする')
        elif r[1] == '品物の名前' and len(body) > 12:
            bad.append(f'{i}: 品物の名前が長い（{len(body)} 字）')
        elif r[1] == '行動' and len(body) > 6:
            bad.append(f'{i}: 行動の名前が長い（{len(body)} 字）')
        elif len(body) > 24:
            bad.append(f'{i}: 長い（{len(body)} 字、24 字まで）')
    for i in out:
        if i not in src:
            bad.append(f'{i}: 元に無い id')
    for b in bad:
        print(b)
    print(f'問題 {len(bad)} 件')
    return len(bad)


if __name__ == '__main__':
    sys.exit(1 if check(sys.argv[1]) else 0)
