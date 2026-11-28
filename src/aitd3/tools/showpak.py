"""組み立てた build/ENGLISH.PAK の書類を、日本語に戻して表示する: python tools/showpak.py 番号...（確認用）"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')
import build, pak

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
cm = build.CMap()
inv = {v: k for k, v in cm.idx.items()}


def show(b):
    out = ''
    i = 0
    while i < len(b):
        c = b[i]
        if 0x80 <= c <= 0xaf and i + 1 < len(b):
            out += inv.get((c - 0x80) * 79 + b[i + 1] - 0xb0, '?')
            i += 2
            continue
        if c == 13:
            out += '¶'
        elif c == 10:
            out += '\n'
        elif c < 0x20:
            out += '<%02x>' % c
        else:
            out += chr(c)
        i += 1
    return out


ents = pak.read_pak(os.path.join(ROOT, 'build', 'ENGLISH.PAK'))
for a in sys.argv[1:]:
    n = int(a)
    e = ents[n]
    data = e['data']
    print('==', n)
    print(show(data))
