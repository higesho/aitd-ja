"""ITD_RESS.PAK の 80 番（「THE DAY AFTER」の絵）を日本語に描き替える → build/INDARK3/ITD_RESS.PAK

  絵は 320×200 の点 64000 バイト + 色 768 バイト。暗い枠（色 127）の中に字（色 112）。
  ほかの項目は元のまま（縮めたまま写す）。
"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pak
from build import load_bdf
from an43 import raw_records

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = os.path.join(ROOT, '..', 'INDARK3', 'ITD_RESS.PAK')
PIC = 80
TEXT = 'その翌日'
BOX, BODY, EDGE = 127, 112, 120


def render16(text, gap=2):
    bdf = load_bdf(os.path.join(ROOT, 'font', 'shnmk16b.bdf'))
    on = set()
    x = 0
    for ch in text:
        e = ch.encode('euc_jp')
        rows = bdf[((e[0] & 0x7f) << 8) | (e[1] & 0x7f)]
        for y, r in enumerate(rows):
            for dx in range(16):
                if (r >> (15 - dx)) & 1:
                    on.add((y, x + dx))
        x += 16 + gap
    return on


def main():
    recs = raw_records(SRC)
    ents = pak.read_pak(SRC)
    d = bytearray(ents[PIC]['data'])
    a = np.frombuffer(bytes(d[:64000]), np.uint8).reshape(200, 320).copy()
    # 元の字を消す（枠の中を枠の色で塗る）
    ys, xs = np.where((a != 96) & (a != BOX))
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    a[y0:y1, x0:x1] = BOX
    on = render16(TEXT)
    h = max(y for y, _ in on) + 1 - min(y for y, _ in on)
    w = max(x for _, x in on) + 1
    oy = (y0 + y1) // 2 - h // 2 - min(y for y, _ in on)
    ox = (x0 + x1) // 2 - w // 2
    for (y, x) in on:
        for dy, dx in ((0, 1), (1, 0), (1, 1)):  # 右下に薄い影
            q = (y + dy, x + dx)
            if q not in on:
                a[oy + q[0], ox + q[1]] = EDGE
    for (y, x) in on:
        a[oy + y, ox + x] = BODY
    d[:64000] = a.tobytes()
    n = len(recs)
    out = bytearray(4 + 4 * n + 4)
    offs = []
    for i in range(n):
        offs.append(len(out))
        if i == PIC:
            out += struct.pack('<IIIBBH', 0, len(d), len(d), 0, 0, 0) + d
        else:
            out += recs[i]
    struct.pack_into('<I', out, 0, struct.unpack_from('<I', open(SRC, 'rb').read(), 0)[0])
    for i, o in enumerate(offs):
        struct.pack_into('<I', out, 4 + 4 * i, o)
    dst = os.path.join(ROOT, 'build', 'INDARK3', 'ITD_RESS.PAK')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(out)
    chk = pak.read_pak(dst)
    assert all((c and c['data']) == (e and e['data']) for i, (c, e) in enumerate(zip(chk, ents)) if i != PIC)
    assert chk[PIC]['data'] == bytes(d)
    print(f'ITD_RESS.PAK {len(out)} バイト（元 {os.path.getsize(SRC)}）')
    if '--png' in sys.argv:
        from PIL import Image
        im = Image.frombytes('P', (320, 200), bytes(d[:64000]))
        im.putpalette(bytes(min(255, c * 4) for c in d[64000:]))
        im.convert('RGB').resize((640, 400), Image.NEAREST).save(sys.argv[sys.argv.index('--png') + 1])


if __name__ == '__main__':
    main()
