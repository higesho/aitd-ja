"""INDARK.EXE の像（orig/indark_img.bin）を 16 ビットで逆アセンブルする: python dis.py 開始 長さ"""
import sys, capstone
img = open(sys.argv[3] if len(sys.argv) > 3 else 'orig/indark_img.bin', 'rb').read()
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
a = int(sys.argv[1], 16); n = int(sys.argv[2], 16)
for i in md.disasm(img[a:a + n], a):
    print(f'{i.address:06x} ({i.address>>4:04x}:{i.address&15:x}) {i.bytes.hex():<16} {i.mnemonic} {i.op_str}')
