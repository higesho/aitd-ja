"""game.gog（MODE2/2352 の CD 像、データは各区画の 24 バイト目から）からファイルを読む。python iso.py ls <dir> / get <path> <out>"""
import struct, sys, os
ISO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'GAME.GOG')
def sec(f, lba, n=1):
    out = b''
    for i in range(n):
        f.seek((lba + i) * 2352 + 24); out += f.read(2048)
    return out
def entries(f, lba, size):
    d = sec(f, lba, (size + 2047) // 2048); p = 0; res = []
    while p < len(d):
        rl = d[p]
        if rl == 0:
            p = (p // 2048 + 1) * 2048; continue
        el, = struct.unpack_from('<I', d, p + 2); sz, = struct.unpack_from('<I', d, p + 10)
        fl = d[p + 25]; nl = d[p + 32]; nm = d[p + 33:p + 33 + nl].decode('latin1').split(';')[0]
        res.append((nm, el, sz, fl & 2)); p += rl
    return res
def find(f, path):
    pvd = sec(f, 16); lba, = struct.unpack_from('<I', pvd, 156 + 2); size, = struct.unpack_from('<I', pvd, 156 + 10)
    for part in [x for x in path.replace(chr(92), '/').split('/') if x]:
        for nm, l, s, d in entries(f, lba, size):
            if nm.upper() == part.upper(): lba, size = l, s; break
        else: return None
    return lba, size
if __name__ == '__main__':
    f = open(ISO, 'rb')
    if sys.argv[1] == 'ls':
        l, s = find(f, sys.argv[2] if len(sys.argv) > 2 else '')
        for e in entries(f, l, s): print(e)
    else:
        l, s = find(f, sys.argv[2]); open(sys.argv[3], 'wb').write(sec(f, l, (s + 2047) // 2048)[:s])
