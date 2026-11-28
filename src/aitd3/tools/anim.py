"""場面の動画（AN*.PAK）を読む。0 番 = 色 768 + 2 + 絵 64000、1 番から = 前の絵との差分"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pak


def apply(frame, buf):
    """差分 frame（先頭 4 バイトは長さ）を buf（bytearray 64000）に当てる。未知の符号は例外"""
    p, d = 4, 0
    end = 4 + struct.unpack_from('<I', frame, 0)[0]
    while p < len(frame):
        c = frame[p]; p += 1
        if c == 0:
            break
        if c == 1 or c == 2:
            v = frame[p]; p += 1
            if v:
                buf[d:d + c] = bytes([v]) * c
            d += c
        elif c == 3:
            n, v = frame[p], frame[p + 1]; p += 2
            if v:
                buf[d:d + n] = bytes([v]) * n
            d += n
        elif c == 4:
            n = struct.unpack_from('<H', frame, p)[0]; v = frame[p + 2]; p += 3
            if v:
                buf[d:d + n] = bytes([v]) * n
            d += n
        else:
            raise ValueError(f'未知の符号 {c:#x} @ {p - 1}')
    return d, p, end


def frames(path):
    """(色, [絵 bytes ...]) を返す"""
    e = pak.read_pak(path)
    d0 = e[0]['data']
    pal = d0[:768]
    buf = bytearray(d0[770:770 + 64000])
    out = [bytes(buf)]
    bad = []
    for x in e[1:]:
        if x is None:
            out.append(bytes(buf)); continue
        dd = x['data']
        if len(dd) == 64770:
            buf[:] = dd[770:]
        elif len(dd) == 64000:
            buf[:] = dd
        else:
            try:
                apply(dd, buf)
            except (ValueError, IndexError):
                bad.append(len(out))
        out.append(bytes(buf))
    frames.bad = bad
    return pal, out
