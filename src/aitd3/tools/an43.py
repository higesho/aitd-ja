"""最初の場面（AN43.PAK）の見出し 2 つを日本語の字に描き替える。

  元の絵: 146 番で「SAN FRANCISCO:CARNBY'S OFFICE」が出て、176〜190 番で色を替えて消える。
          191 番で「JULY 2ND 1925」が出て、208〜227 番で消える。
  色の替わり方は「元の色 → その絵での色」で決まっているので、日本語の字を元の見出しの色で描き、
  絵ごとに同じ対応で色を替える。見出しの帯（y 140〜169）の外は元のまま。

  python tools/an43.py [--png 確かめる絵の置き場]  → build/INDARK3/AN43.PAK
"""
import os, sys, struct
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pak, anim
from build import load_bdf

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = os.path.join(ROOT, '..', 'INDARK3', 'AN43.PAK')
Y0, Y1 = 140, 170
BASE = 111          # 見出しの無い絵
CAPS = [  # (出る絵, 次の見出しの絵, 文, 字の色, 縁の色)
    (146, 191, 'サンフランシスコ：カーンビーの事務所', 116, 125),
    (191, 252, '1925年7月2日', 117, 124),
]

_k12 = _a12 = None


def glyph(ch):
    """1 字の点の並び（12 行）と幅"""
    global _k12, _a12
    if _k12 is None:
        _k12 = load_bdf(os.path.join(ROOT, 'font', 'shnmk12.bdf'))
        _a12 = load_bdf(os.path.join(ROOT, 'font', 'shnm6x12a.bdf'))
    if ord(ch) < 0x80:
        rows = _a12[ord(ch)]
        return [[(r >> (7 - x)) & 1 for x in range(6)] for r in rows], 6
    e = ch.encode('euc_jp')
    rows = _k12[((e[0] & 0x7f) << 8) | (e[1] & 0x7f)]
    return [[(r >> (15 - x)) & 1 for x in range(12)] for r in rows], 12


def render(text, cx, top, body, edge, gap=1):
    """文を中央 cx に描いた {(y, x): 色}。字は body、まわり 1 点を edge"""
    gl = [glyph(c) for c in text]
    w = sum(g[1] for g in gl) + gap * (len(gl) - 1)
    x = cx - w // 2
    on = set()
    for rows, gw in gl:
        for y, r in enumerate(rows):
            for dx, b in enumerate(r):
                if b:
                    on.add((top + y, x + dx))
        x += gw + gap
    px = {}
    for (y, x) in on:
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                q = (y + dy, x + dx)
                if q not in on:
                    px[q] = edge
    for q in on:
        px[q] = body
    return px


def color_maps(A, ref, end):
    """見出しの元の色 → 各絵での色（多い方）。元の字の点だけで数える"""
    R, B = A[ref], A[BASE]
    T = np.zeros_like(R, bool)
    T[Y0:Y1] = (R != A[ref - 1])[Y0:Y1] & (R != B)[Y0:Y1]
    ys, xs = np.where(T)
    maps = {}
    for i in range(ref, end):
        m = defaultdict(Counter)
        for y, x in zip(ys, xs):
            m[int(R[y, x])][int(A[i][y, x])] += 1
        maps[i] = {c: v.most_common(1)[0][0] for c, v in m.items()}
    xs_ = xs[(R[ys, xs] != 96)]
    return maps, (int(xs_.min()) + int(xs_.max()) + 1) // 2, int(ys.min())


def encode(prev, cur):
    """差分の符号（先頭 4 バイトは長さ）。0 の色は書けない（0 は飛ばす印）"""
    out = bytearray()
    i, n = 0, len(cur)
    while i < n:
        j = i
        if cur[i] == prev[i]:
            while j < n and cur[j] == prev[j]:
                j += 1
            v = 0
        else:
            v = cur[i]
            assert v != 0, '色 0 は書けない'
            while j < n and cur[j] == v:
                j += 1
        k = j - i
        while k > 0:
            if k >= 256:
                m = min(k, 0xffff)
                out += bytes([4]) + struct.pack('<H', m) + bytes([v])
            elif k > 2:
                m = k
                out += bytes([3, m, v])
            else:
                m = k
                out += bytes([m, v])
            k -= m
        i = j
    out += b'\0'
    return struct.pack('<I', len(out)) + bytes(out)


def raw_records(path):
    """元の PAK の項目ごとの生のバイト（縮めたまま）"""
    d = open(path, 'rb').read()
    first = struct.unpack_from('<I', d, 4)[0]
    n = first // 4 - 1
    offs = [struct.unpack_from('<I', d, 4 + 4 * i)[0] for i in range(n)]
    ends = sorted(set(offs + [len(d)]))
    return [d[o:ends[ends.index(o) + 1]] for o in offs]


def main():
    pal, fr = anim.frames(SRC)
    A = [np.frombuffer(b, np.uint8).reshape(200, 320) for b in fr]
    new = [a.copy() for a in A]
    for ref, end, text, body, edge in CAPS:
        maps, cx, top = color_maps(A, ref, end)
        px = render(text, cx, top, body, edge)
        for i in range(ref, end):
            band = A[BASE][Y0:Y1].copy()
            for (y, x), c in px.items():
                v = maps[i].get(c, c)
                band[y - Y0, x] = v
            new[i][Y0:Y1] = band
    # 帯の外は元のまま（帯の外で変わる絵は無いことを確かめる）
    for i in range(CAPS[0][0], len(A)):
        assert (new[i][:Y0] == A[i][:Y0]).all() and (new[i][Y1:] == A[i][Y1:]).all()
    recs = raw_records(SRC)
    n = len(recs)
    out = bytearray(4 + 4 * n + 4)
    offs = []
    first = CAPS[0][0]
    for i in range(n):
        offs.append(len(out))
        if i < first:
            out += recs[i]
        else:
            data = encode(new[i - 1].tobytes(), new[i].tobytes())
            # 確かめ: 当てると同じ絵になる
            buf = bytearray(new[i - 1].tobytes())
            anim.apply(data, buf)
            assert bytes(buf) == new[i].tobytes(), i
            out += struct.pack('<IIIBBH', 0, len(data), len(data), 0, 0, 0) + data
    struct.pack_into('<I', out, 0, struct.unpack_from('<I', open(SRC, 'rb').read(), 0)[0])
    for i, o in enumerate(offs):
        struct.pack_into('<I', out, 4 + 4 * i, o)
    dst = os.path.join(ROOT, 'build', 'INDARK3', 'AN43.PAK')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(out)
    # 読み直して確かめる
    pal2, fr2 = anim.frames(dst)
    assert all(fr2[i] == new[i].tobytes() for i in range(len(new))), '読み直しが合わない'
    print(f'AN43.PAK {len(out)} バイト（元 {os.path.getsize(SRC)}）')
    if '--png' in sys.argv:
        from PIL import Image
        d = sys.argv[sys.argv.index('--png') + 1]
        P = bytes(min(255, c * 4) for c in pal)
        for i in (146, 178, 182, 191, 212, 218):
            im = Image.frombytes('P', (320, 200), fr2[i]); im.putpalette(P)
            im.convert('RGB').point(lambda v: min(255, v * 3)).resize((640, 400), Image.NEAREST).save(os.path.join(d, f'an43_{i}.png'))


if __name__ == '__main__':
    main()
