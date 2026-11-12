import struct,json,math,collections,csv,gzip,re,os
csv.field_size_limit(1<<30)
DBC='/home/bronzebeard/bb-runtime/run/data/dbc/'
D=os.environ.get('Q456DB','/home/bronzebeard/p19q456/before/db/')
WCR='/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/'
def dbc(name):
    b=open(DBC+name,'rb').read(); _,n,f,rs,ss=struct.unpack_from('<4s4I',b,0)
    strs=b[20+n*rs:]
    return [(struct.unpack_from('<%dI'%f,b,20+i*rs),struct.unpack_from('<%df'%f,b,20+i*rs)) for i in range(n)], strs
def dbcstr(strs,off): return strs[off:strs.index(b'\0',off)].decode('utf-8','replace')
def rd(t):
    f=open(D+t+'.tsv',encoding='utf-8',errors='replace'); h=f.readline().rstrip('\n').split('\t')
    for l in f:
        p=l.rstrip('\n').split('\t')
        if len(p)==len(h): yield dict(zip(h,p))
def cols(t): return open(D+t+'.tsv').readline().rstrip('\n').split('\t')
def cache(name):
    out={}
    for n,r in enumerate(csv.DictReader(gzip.open(WCR+name+'.tsv.gz','rt',encoding='utf-8',errors='replace',newline=''),delimiter='\t',quoting=csv.QUOTE_NONE),start=2):
        r['_row']=n; out[r['entry']]=r
    return out
def qcache(): return cache('questcache')
def n(v):
    v=(v or '').strip()
    if v=='' or v=='(NULL)': return '0'
    try:
        f=float(v)
        if f.is_integer():
            i=int(f)
            if i>=2**31: i-=2**32
            return str(i)
        return f"{f:.4f}".rstrip('0').rstrip('.')
    except ValueError: return v
BS=chr(92)
def esc(s): return s.replace(BS,BS+BS).replace("'",BS+"'")
