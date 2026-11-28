"""Alone in the Dark 1 の PAK を読む・書く。

  形: [0 u32][位置 u32 × n] … 各項目は位置に [追加の長さ u32][追加] {縮めた大きさ u32, 元の大きさ u32, 縮め方 u8, 印 u8, 名前の長さ u16}[名前][中身]
  縮め方 0 = そのまま、1 = PKZIP の implode（印 bit1: 8K 辞書、bit2: 字の木あり）、4 = deflate

  python pak.py list <PAK>
  python pak.py dump <PAK> <出先>
"""
import os, struct, sys, zlib


class Bits:
    def __init__(self, d):
        self.d, self.p, self.b, self.n = d, 0, 0, 0

    def get(self, k):
        while self.n < k:
            self.b |= (self.d[self.p] if self.p < len(self.d) else 0) << self.n
            self.p += 1
            self.n += 8
        v = self.b & ((1 << k) - 1)
        self.b >>= k
        self.n -= k
        return v


def read_tree(d, pos, n):
    """implode の木（Shannon-Fano）: 長さの並びを返す"""
    cnt = d[pos] + 1
    pos += 1
    lens = []
    for i in range(cnt):
        b = d[pos + i]
        lens += [(b & 15) + 1] * ((b >> 4) + 1)
    assert len(lens) == n, (len(lens), n)
    return lens, pos + cnt


def sf_codes(lens):
    """Info-ZIP の explode と同じ: 正準の符号（短い方から昇順）、入力は下位ビットから読み、反転して上から合わせる"""
    n = len(lens)
    order = sorted(range(n), key=lambda i: (lens[i], i))
    table = {}
    code, prev = 0, lens[order[0]]
    for k, i in enumerate(order):
        L = lens[i]
        code <<= (L - prev)
        prev = L
        table[(L, code)] = i
        code += 1
    return table


def decode(bits, table, maxlen):
    v = 0
    for L in range(1, maxlen + 1):
        v = (v << 1) | (bits.get(1) ^ 1)
        if (L, v) in table:
            return table[(L, v)]
    raise ValueError('符号が読めない')


def explode(d, size, flags):
    pos = 0
    big = bool(flags & 2)
    lit = bool(flags & 4)
    if lit:
        llens, pos = read_tree(d, pos, 256)
        ltab = sf_codes(llens)
    lenl, pos = read_tree(d, pos, 64)
    distl, pos = read_tree(d, pos, 64)
    lentab, disttab = sf_codes(lenl), sf_codes(distl)
    bits = Bits(d[pos:])
    out = bytearray()
    minm = 3 if lit else 2
    while len(out) < size:
        if bits.get(1):
            out.append(decode(bits, ltab, 16) if lit else bits.get(8))
        else:
            low = bits.get(7 if big else 6)
            hi = decode(bits, disttab, 16)
            dist = (hi << (7 if big else 6) | low) + 1
            ln = decode(bits, lentab, 16)
            if ln == 63:
                ln += bits.get(8)
            ln += minm
            for _ in range(ln):
                out.append(out[-dist] if dist <= len(out) else 0)
    return bytes(out[:size])


def read_pak(path):
    d = open(path, 'rb').read()
    first = struct.unpack_from('<I', d, 4)[0]
    n = first // 4 - 1
    offs = [struct.unpack_from('<I', d, 4 + 4 * i)[0] for i in range(n)]
    ents = []
    for i, o in enumerate(offs):
        if o == 0 or o >= len(d):
            ents.append(None)
            continue
        add = struct.unpack_from('<I', d, o)[0]
        p = o + 4 + add
        csz, usz, comp, flag, nlen = struct.unpack_from('<IIBBH', d, p)
        p += 12
        name = d[p:p + nlen]
        p += nlen
        raw = d[p:p + csz]
        if comp == 0:
            data = raw[:usz]
        elif comp == 1:
            data = explode(raw, usz, flag)
        elif comp == 4:
            data = zlib.decompress(raw, -15)[:usz]
        else:
            raise ValueError(f'縮め方 {comp}')
        ents.append(dict(add=d[o + 4:o + 4 + add], comp=comp, flag=flag, name=name, data=data, csz=csz))
    return ents


def write_pak(path, datas):
    """縮めずに書く（縮め方 0）"""
    n = len(datas)
    out = bytearray(4 + 4 * n + 4)
    offs = []
    for data in datas:
        offs.append(len(out))
        out += struct.pack('<IIIBBH', 0, len(data), len(data), 0, 0, 0)
        out += data
    for i, o in enumerate(offs):
        struct.pack_into('<I', out, 4 + 4 * i, o)
    open(path, 'wb').write(out)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'list':
        for i, e in enumerate(read_pak(a[1])):
            print(i, e and (e['comp'], e['flag'], e['csz'], len(e['data']), e['name'], e['data'][:40]))
    elif a[0] == 'dump':
        os.makedirs(a[2], exist_ok=True)
        for i, e in enumerate(read_pak(a[1])):
            if e:
                open(os.path.join(a[2], f'{i:03d}.bin'), 'wb').write(e['data'])
