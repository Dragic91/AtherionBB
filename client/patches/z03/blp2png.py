import sys, os, struct
from PIL import Image

def load_blp(p):
    d = open(p, 'rb').read()
    if d[:4] == b'BLP2' and d[8] == 3:
        w, h = struct.unpack_from('<II', d, 12)
        off = struct.unpack_from('<I', d, 20)[0]
        raw = d[off:off + w * h * 4]
        return Image.frombuffer('RGBA', (w, h), raw, 'raw', 'BGRA', 0, 1)
    im = Image.open(p); im.load(); return im

if __name__ == '__main__':
    for p in sys.argv[2:]:
        im = load_blp(p)
        out = os.path.join(sys.argv[1], p.replace('/mnt/e/Bronzebeard/work/z03/art/', '').replace('/', '_') + '.png')
        im.convert('RGBA').save(out)
        print(out, im.size, im.mode)
