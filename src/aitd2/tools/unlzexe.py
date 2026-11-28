"""LZEXE（0.90 / 0.91）で縮めた EXE を展開する: python unlzexe.py 入力 出力 [像だけ.bin]

  出力は普通の MZ（再配置表つき）。像だけ.bin を指定すると、ヘッダーを除いた像も書く
"""
import struct, sys


class Bits:
    def __init__(self, d, p):
        self.d, self.p = d, p
        self.buf = self.word()
        self.cnt = 16

    def word(self):
        v = struct.unpack_from('<H', self.d, self.p)[0]
        self.p += 2
        return v

    def byte(self):
        v = self.d[self.p]
        self.p += 1
        return v

    def bit(self):
        b = self.buf & 1
        self.cnt -= 1
        if self.cnt == 0:
            self.buf = self.word()
            self.cnt = 16
        else:
            self.buf >>= 1
        return b


def unpack(d):
    h = list(struct.unpack_from('<16H', d, 0))
    sig = d[0x1c:0x20]
    ver = 90 if sig == b'LZ09' else 91 if sig == b'LZ91' else None
    if not ver:
        raise ValueError('LZEXE ではない')
    hdr = h[4] * 16
    stub = hdr + h[0x0b] * 16          # 解凍部の区画（初期 CS）
    inf = struct.unpack_from('<8H', d, stub)
    ip, cs, sp, ss, csize = inf[0], inf[1], inf[2], inf[3], inf[4]
    # 再配置
    rel = []
    if ver == 90:
        p = stub + 0x19d
        for seg in range(16):
            cnt = struct.unpack_from('<H', d, p)[0]; p += 2
            for _ in range(cnt):
                off = struct.unpack_from('<H', d, p)[0]; p += 2
                rel.append((off, seg * 0x1000))
    else:
        p = stub + 0x158
        seg = off = 0
        while True:
            span = d[p]; p += 1
            if span == 0:
                span = struct.unpack_from('<H', d, p)[0]; p += 2
                if span == 0:
                    seg += 0x0fff
                    continue
                elif span == 1:
                    break
            off += span
            seg += (off & ~0x0f) >> 4
            off &= 0x0f
            rel.append((off, seg))
    # 本体
    src = hdr + (h[0x0b] - csize) * 16
    b = Bits(d, src)
    out = bytearray()
    while True:
        if b.bit():
            out.append(b.byte())
            continue
        if not b.bit():
            ln = b.bit() * 2 + b.bit() + 2
            span = b.byte() | 0xff00
            span -= 0x10000
        else:
            lo = b.byte()
            hi = b.byte()
            span = lo | ((hi & ~0x07) << 5) | 0xe000
            span -= 0x10000
            ln = (hi & 0x07) + 2
            if ln == 2:
                ln = b.byte()
                if ln == 0:
                    break
                if ln == 1:
                    continue
                ln += 1
        for _ in range(ln):
            out.append(out[len(out) + span])
    return out, rel, (ip, cs, sp, ss), h


def build_mz(img, rel, regs, h):
    ip, cs, sp, ss = regs
    nrel = len(rel)
    hdr_size = (0x1c + nrel * 4 + 15) // 16 * 16
    hdr_size = max(hdr_size, 0x20)
    total = hdr_size + len(img)
    hd = bytearray(hdr_size)
    struct.pack_into('<14H', hd, 0, 0x5a4d, total % 512, (total + 511) // 512, nrel, hdr_size // 16,
                     h[5], h[6], ss, sp, 0, ip, cs, 0x1c, 0)
    for i, (o, s) in enumerate(rel):
        struct.pack_into('<HH', hd, 0x1c + i * 4, o, s)
    return bytes(hd) + bytes(img)


if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    img, rel, regs, h = unpack(d)
    open(sys.argv[2], 'wb').write(build_mz(img, rel, regs, h))
    if len(sys.argv) > 3:
        open(sys.argv[3], 'wb').write(img)
    print('像', hex(len(img)), '再配置', len(rel), 'cs:ip', hex(regs[1]), hex(regs[0]), 'ss:sp', hex(regs[3]), hex(regs[2]))
