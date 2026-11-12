import struct,json,math,collections,csv,gzip,re
csv.field_size_limit(1<<30)
DBC='/home/bronzebeard/bb-runtime/run/data/dbc/'
D='/home/bronzebeard/p19q23/before/db/'
def dbc(name):
    b=open(DBC+name,'rb').read(); _,n,f,rs,ss=struct.unpack_from('<4s4I',b,0)
    return [(struct.unpack_from('<%dI'%f,b,20+i*rs),struct.unpack_from('<%df'%f,b,20+i*rs)) for i in range(n)]
def rd(t):
    f=open(D+t+'.tsv',encoding='utf-8',errors='replace'); h=f.readline().rstrip('\n').split('\t')
    for l in f:
        p=l.rstrip('\n').split('\t')
        if len(p)==len(h): yield dict(zip(h,p))
def cache(name):
    out={}
    for r in csv.DictReader(gzip.open(f'/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/{name}.tsv.gz','rt',encoding='utf-8',errors='replace',newline=''),delimiter='\t',quoting=csv.QUOTE_NONE):
        out[r['entry']]=r
    return out
def qcache():
    out={}
    rdr=csv.DictReader(gzip.open('/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz','rt',encoding='utf-8',errors='replace',newline=''),delimiter='\t',quoting=csv.QUOTE_NONE)
    for n,r in enumerate(rdr,start=2):
        r['_row']=n; out[r['entry']]=r
    return out
def n(v):
    v=(v or '').strip()
    if v=='' : return '0'
    try:
        f=float(v)
        if f.is_integer():
            i=int(f)
            if i>=2**31: i-=2**32
            return str(i)
        return f"{f:.4f}".rstrip('0').rstrip('.')
    except ValueError: return v
