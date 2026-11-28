# 訳の組を translation/work/ に作る
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract, layout
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(HERE, '..', 'translation'); W = os.path.join(T, 'work')
COLS = {'book': 17, 'letter': 15, 'notebook': 16, 'intro_l': 12, 'intro_r': 13}
ROWS = {'book': 12, 'letter': 11, 'notebook': 11, 'intro_l': 11, 'intro_r': 11}
NL = chr(92) + 'n'


def rows(name):
    return [l.rstrip('\n').split('\t') for l in open(os.path.join(T, 'en', name), encoding='utf-8')]


def budget(pid, en):
    doc = int(pid[1:3])
    k = extract.KIND[doc]
    c, r = COLS[k], ROWS[k]
    segs = en.split(NL)
    lines = r
    for s in segs:
        if s == '':
            lines -= 0.5  # 空行は半行の空き
    n = len([s for s in segs if s])
    # 段落・中央の行ごとに平均で半行ぶん余る
    return max(10, int(c * (lines - n * 0.5)))


def main():
    os.makedirs(W, exist_ok=True)
    D = rows('D.tsv')
    batches, cur, n = [], [], 0
    for pid, en in D:
        cur.append((pid, en)); n += len(en.split())
        if n >= 1300:
            batches.append(cur); cur, n = [], 0
    if cur:
        batches.append(cur)
    for k, b in enumerate(batches):
        with open(os.path.join(W, f'D{k + 1:02d}.tsv'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('# id\t上限（全角の字数の目安。超えないこと）\t英文（1 行 = 画面の 1 ページ）\n')
            for pid, en in b:
                doc = int(pid[1:3])
                f.write(f'{pid}\t{budget(pid, en)}\t{en}\n')
    with open(os.path.join(W, 'S01.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# id\t種類\t英文（システムの文・品物の名前・知らせ）\n')
        for i, en in rows('S.tsv'):
            num = int(i[1:])
            kind = '品物の名前' if 201 <= num <= 266 else '行動' if 21 <= num <= 33 else 'メニュー' if num < 100 else '知らせ・名前'
            f.write(f'{i}\t{kind}\t{en}\n')
        for i, en in rows('CR.tsv'):
            f.write(f'{i}\tスタッフ紹介の役職\t{en}\n')
    print(len(batches), 'batches')


if __name__ == '__main__':
    main()
