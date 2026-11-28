# 訳の組を translation/work/ に作る（Alone in the Dark 2）
import os, re, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract, layout
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(HERE, '..', 'translation'); W = os.path.join(T, 'work')
# 全角の字数（1 行）と行数（1 ページ）
COLS = {'book': 17, 'letter': 15, 'cap_a': 23, 'cap_b': 26, 'cap_b4': 26, 'full': 26}
ROWS = {'book': 13, 'letter': 12, 'cap_a': 2, 'cap_b': 2, 'cap_b4': 2, 'full': 14}
NL = chr(92) + 'n'


def rows(name):
    return [l.rstrip('\n').split('\t') for l in open(os.path.join(T, 'en', name), encoding='utf-8')]


def en_pages(n, k):
    """書類 n の #P の区切り k が、英語で何ページになるか"""
    d = extract.raw(n).split(b'\x1a')[0]
    secs = re.split(rb'#P', d)
    s = secs[k] + b'\x1a'
    pg, _ = layout.simulate(s, extract.KIND[n])
    return max(1, len([p for p in pg if p]))


def budget(pid, en):
    n = int(pid[1:3])
    kind = extract.KIND[n]
    c, r = COLS[kind], ROWS[kind]
    segs = en.split(NL)
    if kind in extract.CAPTION:
        # 字幕は行の数が決まっている。論理行ごとに折るので、行の数ぶんの端数を引く
        return c * r - 2 * len(segs)
    pages = en_pages(n, int(pid.split('_s')[1]))
    lines = r * pages
    gaps = sum(1 for s in segs if s == '')
    paras = sum(1 for s in segs if s)
    return max(10, int(c * (lines - gaps * 0.5 - paras * 0.5)))


def main():
    os.makedirs(W, exist_ok=True)
    D = rows('D.tsv')
    batches, cur, n = [], [], 0
    for pid, en in D:
        cur.append((pid, en)); n += len(en.split())
        if n >= 1400:
            batches.append(cur); cur, n = [], 0
    if cur:
        batches.append(cur)
    for k, b in enumerate(batches):
        with open(os.path.join(W, f'D{k + 1:02d}.tsv'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('# id\t上限（全角の字数。記号を除く。超えないこと）\t英文\n')
            for pid, en in b:
                f.write(f'{pid}\t{budget(pid, en)}\t{en}\n')
    with open(os.path.join(W, 'S01.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# id\t種類\t英文（システムの文・品物の名前・知らせ）\n')
        for i, en in rows('S.tsv'):
            num = int(i[1:5])
            if 201 <= num <= 320 and not re.match(r'^(What|If|it has|in the|That|Pretty|do not|Hey|Poison!)', en):
                kind = '品物の名前'
            elif 20 <= num <= 33:
                kind = '行動'
            elif num < 100:
                kind = 'メニュー'
            elif 2000 <= num <= 2023:
                kind = 'トランプのカードの名前'
            elif num == 1001 or 1002 <= num <= 1099:
                kind = 'カーンビーの独り言'
            else:
                kind = '知らせ・台詞'
            f.write(f'{i}\t{kind}\t{en}\n')
    print(len(batches), 'batches')


if __name__ == '__main__':
    main()
