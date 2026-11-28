"""英文を translation/en/ に書き出す。

  S.tsv  … ENGLISH.PAK の 0 番（@番号:文）。id = S番号
  D.tsv  … 本・手紙（1〜18, 20, 21）。画面の 1 ページ = 1 行。id = D書類_pページ
           文の中: 「\n」 は改行（段落の終わり）、「\n\n」 は空行（1 行の半分の空き）、行頭の #C は中央、#T は字下げ
  CR.tsv … スタッフ紹介（19）の役職の行。人名は英語のまま
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
KIND = {1: 'letter', 2: 'book', 3: 'book', 4: 'book', 5: 'book', 6: 'book', 7: 'notebook', 8: 'book',
        9: 'letter', 10: 'book', 11: 'letter', 12: 'letter', 13: 'book', 14: 'book', 15: 'book', 16: 'book',
        17: 'letter', 18: 'book', 19: 'credits', 20: 'intro_l', 21: 'intro_r'}
VOICE = {1: 2, 2: 3, 3: 9, 4: 10, 5: 11, 6: 12, 7: 18, 8: 4, 9: 19, 10: 14, 11: 15, 12: 16, 13: 17, 14: 8,
         15: 7, 16: 5, 17: 6, 18: 13, 20: 0, 21: 1}


def dec(b):
    return b.decode('cp850')


def esc(s):
    return s.replace('\t', ' ').replace('\n', '\\n')


def page_text(lines):
    out = ''
    for y, w, words, center, soft, gap in lines:
        ws = [x for x in words]
        txt = ''
        for x in ws:
            if x == b'#T':
                txt += '#T'
            else:
                txt += (' ' if txt and not txt.endswith('#T') else '') + dec(x)
        if center:
            txt = '#C' + txt
        out += txt
        if soft:
            out += ' '
        elif gap:
            out += '\n\n'
        else:
            out += '\n'
    return out.rstrip('\n ').replace(' \n', '\n')


def pages_of(doc):
    d = open(os.path.join(ROOT, 'orig', 'en1', f'{doc:03d}.bin'), 'rb').read()
    pages, over = layout.simulate(d, KIND[doc])
    assert not over, (doc, over)
    return pages


def main():
    os.makedirs(os.path.join(ROOT, 'translation', 'en'), exist_ok=True)
    t = open(os.path.join(ROOT, 'orig', 'en1', '000.bin'), 'rb').read()
    with open(os.path.join(ROOT, 'translation', 'en', 'S.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for m in re.finditer(rb'@(\d+):([^\r\n]*)', t):
            f.write(f'S{int(m.group(1)):04d}\t{esc(dec(m.group(2)))}\n')
    with open(os.path.join(ROOT, 'translation', 'en', 'D.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for doc in sorted(KIND):
            if doc == 19:
                continue
            for pi, lines in enumerate(pages_of(doc)):
                f.write(f'D{doc:02d}_p{pi:02d}\t{esc(page_text(lines))}\n')
    cr = open(os.path.join(ROOT, 'orig', 'en1', '019.bin'), 'rb').read()
    with open(os.path.join(ROOT, 'translation', 'en', 'CR.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        for i, ln in enumerate(cr.split(b'\r\n')):
            s = dec(ln).replace('#P', '')
            body = s.replace('#C', '').replace('#T', '').strip()
            if not body or body == '\x1a' or s.startswith('#T#T#T') or body.startswith(('\xb8', '©')):
                continue
            f.write(f'CR{i:03d}\t{esc(body)}\n')


if __name__ == '__main__':
    main()
