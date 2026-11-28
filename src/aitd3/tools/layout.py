"""Alone in the Dark 3 の本読み（Lire, AITD3.EXE 16D6:080F）と同じ並べ方をまねる。

  幅（測る方）: 字形の幅、空白（幅 0 の字）は 2。語は「幅 + 3」。日本語の字（0x80 以上）は前・後とも 6
  行は 14 ドット。行の終わり: 次の語が入らない（左右揃え）、空行（+7 ドット）、改行の次が # （揃えない）、0x1A（終わり）
  改行 1 つの次が普通の字なら、同じ行の続き（空白と同じ）
  #P 改ページ（ページの頭なら何もしない）、#C 中央、#T 字下げの空き語、#G 絵（高さはここでは数えない）
"""
import struct, os

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, '..', 'orig', 'ress', '001.bin')

# 本読みの呼び方（左, 上, 右, 下）
KINDS = {
    'letter': (60, 10, 245, 190),
    'book': (48, 2, 260, 197),
    'notebook': (50, 20, 250, 199),
}


def box(kind):
    """出し方の名前 → 枠（左, 上, 右, 下）。'x左_上_右_下' は台本の 0x62 で枠を決めるもの"""
    if kind in KINDS:
        return KINDS[kind]
    return tuple(int(v) for v in kind[1:].split('_'))


def cols_rows(kind):
    sx, top, ex, bottom = box(kind)
    cols = (ex - sx + 4 - 3) // 12
    rows = 0
    y = top
    while y <= bottom - 14:
        rows += 1
        y += 14
    return cols, rows

_w = None
last_gcodes = {}  # 直前の simulate で見つけた #G（ページ → 番号の並び）


def charw(c):
    global _w
    if _w is None:
        f = open(FONT, 'rb').read()
        base = f[0]
        tab = struct.unpack_from('>H', f, 6)[0]
        _w = {}
        for k in range(base, 256):
            i = tab + (k - base) * 2
            if i + 2 <= len(f):
                _w[k] = struct.unpack_from('>H', f, i)[0] >> 12
    if c >= 0x80:
        return 6  # 日本語の前・後（DLL が 6 を返す。字の間は 0 なので 1 字 12）
    w = _w.get(c, 0)
    return 2 if w == 0 else w  # 測るときは字の間 0・空白 2（描くときは +1 されるが、元のゲームもそう）


def strw(b):
    return sum(charw(c) for c in b)


def simulate(data, kind, line_h=14, trace=False):
    """data: bytes（0x1A で終わる）。ページごとの行の一覧を返す。行 = (y, 幅, [語...], 中央, 揃え（幅で折れた）, 空き（空行で終わった）)"""
    sx, top, ex, bottom = box(kind)
    maxw = ex - sx + 4
    p = 0
    pages = []
    over = []  # 1 語が幅を超えた
    end = False
    gcodes = {}
    global last_gcodes
    last_gcodes = gcodes
    while not end and p < len(data):
        y = top
        lines = []
        newpage = False
        while y <= bottom - line_h and not end and not newpage:
            words = []
            tot = 0
            flags = 1  # 1 揃え 2 +8 8 中央
            quit_line = False
            while True:
                # # の符号
                while p < len(data) and data[p] == 0x23:
                    code = data[p + 1] if p + 1 < len(data) else 0
                    save = p
                    p += 2
                    if code == 0x50:  # P
                        if y > top:
                            p = save  # 次のページでもう一度読む（元は位置を戻してからページを閉じる）
                            newpage = True
                            break
                    elif code == 0x43:  # C
                        flags = (flags & ~1) | 8
                    elif code == 0x54:  # T
                        w = strw(b'    ') + 3
                        words.append(b'#T')
                        tot += w
                    elif code == 0x47:  # G
                        q0 = p
                        while p < len(data) and 0x30 <= data[p] <= 0x39:
                            p += 1
                        gcodes.setdefault(len(pages), []).append(int(data[q0:p] or b'0'))
                if newpage:
                    break
                q = p
                while q < len(data) and data[q] > 0x20:
                    q += 1
                word = data[p:q]
                term = data[q] if q < len(data) else 0x1A
                w = strw(word) + 3
                if w > maxw:
                    over.append(word)
                    quit_line = True
                    end = True
                    break
                if tot + w > maxw:
                    break  # この語は次の行
                words.append(word)
                tot += w
                p = q + 1
                if term == 0x1A:
                    flags &= ~1
                    end = True
                    break
                if term in (0x0D, 0):
                    if p < len(data) and data[p] < 0x20:
                        p += 1
                        if p < len(data) and data[p] == 0x0D:
                            p += 2
                            flags = (flags & ~1) | 2
                            break
                        if p < len(data) and data[p] == 0x23:
                            flags &= ~1
                            break
            if newpage:
                break  # 元も、#P の前に集めた語は描かずにページを閉じる
            lines.append((y, tot, words, bool(flags & 8), bool(flags & 1), bool(flags & 2)))
            if flags & 1 and len(words) < 2:
                over.append(b'(one word justified)')
            y += line_h + (7 if flags & 2 else 0)
        pages.append(lines)
        if newpage:
            # #P を読んで捨てる
            p += 2
    return pages, over
