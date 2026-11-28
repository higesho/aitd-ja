# 訳の組を translation/work/ に作る（Alone in the Dark 3）
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract, layout
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(HERE, '..', 'translation'); W = os.path.join(T, 'work')
NL = chr(92) + 'n'


def rows(name):
    return [l.rstrip('\n').split('\t') for l in open(os.path.join(T, 'en', name), encoding='utf-8')]


def en_pages(n, k):
    """書類 n の #P の区切り k が、英語で何ページになるか"""
    secs = extract.raw(n).split(b'\x1a')[0].split(b'#P')
    pg, _ = layout.simulate(secs[k] + b'\x1a', extract.KIND[n])
    return max(1, len([p for p in pg if p]))


def budget(pid, en):
    """全角の字数の上限（記号を除く）。1 行の端数・空行のぶんを引いた目安"""
    n = int(pid[1:3])
    kind = extract.KIND[n]
    c, r = layout.cols_rows(kind)
    pages = en_pages(n, int(pid.split('_s')[1]))
    segs = en.split(NL)
    gaps = sum(1 for s in segs if s == '')
    paras = sum(1 for s in segs if s)
    if extract.is_x(kind):
        # 場面の枠は 1 ページに収める。論理行ごとに折るので、行の数ぶんの端数を引く
        return max(8, int(c * (r * pages - gaps * 0.5) - paras * c * 0.4))
    return max(10, int(c * (r * pages - gaps * 0.5 - paras * 0.5)))


def main():
    os.makedirs(W, exist_ok=True)
    D = rows('D.tsv')
    batches, cur, n = [], [], 0
    for pid, en in D:
        cur.append((pid, en)); n += len(en.split())
        if n >= 800:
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
            if 20 <= num <= 33:
                kind = '行動'
            elif num < 100:
                kind = 'メニュー'
            elif (120 <= num <= 161 or 700 <= num <= 799 or 1350 <= num <= 1499) and '!' not in en:
                kind = '品物の名前'
            else:
                kind = '知らせ・台詞'
            f.write(f'{i}\t{kind}\t{en}\n')
    print(len(batches), 'batches')


if __name__ == '__main__':
    main()
