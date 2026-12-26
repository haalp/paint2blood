"""Compares Blood's text and number functions with Python's: python3 text.py SEED COUNT, next to a built ./text."""
import random,struct,subprocess,re,json,unicodedata,sys
from decimal import Decimal,ROUND_HALF_UP,ROUND_HALF_EVEN,getcontext
getcontext().prec=1200
R=random.Random(int(sys.argv[1])); N=int(sys.argv[2])
bits=lambda x:struct.unpack('<Q',struct.pack('<d',x))[0]
fl=lambda b:struct.unpack('<d',struct.pack('<Q',b))[0]
def rf():
    k=R.randrange(8)
    if k==0:
        while 1:
            x=fl(R.getrandbits(64))
            if x==x and abs(x)!=float('inf'): return x
    if k==1: return R.randrange(-10**6,10**6)/R.choice([2,4,8,16,1024])
    if k==2: return float(R.randrange(-10**17,10**17))
    if k==3: return round(R.uniform(-1000,1000),R.randrange(6))
    if k==4: return R.choice([-1,1])*10.0**R.randrange(-320,309)
    if k==5: return fl(R.getrandbits(52))
    if k==6: return R.choice([0.0,-0.0,0.5,-0.5,1.5,2.5,9.5,99.5,0.05,9.995,1e16,1e15,9007199254740993.0,1e-5,1e-4,5e-324,1.7976931348623157e308,2.0**63,2.0**64])
    return R.uniform(-1,1)*10**R.uniform(-20,20)
def fixed(x,d,m):
    q=Decimal(x).quantize(Decimal(1).scaleb(-d),rounding=m); s=format(q,'f')
    return s if s[0]=='-' or struct.pack('>d',x)[0]<128 else '-'+s
def sci(x,d):
    if x==0: return ('-' if struct.pack('>d',x)[0]>127 else '')+'0'+('.'+'0'*d if d else '')+'e+00'
    D=Decimal(x);e=D.adjusted();q=D.scaleb(-e).quantize(Decimal(1).scaleb(-d),rounding=ROUND_HALF_UP)
    if abs(q)>=10: e+=1;q=D.scaleb(-e).quantize(Decimal(1).scaleb(-d),rounding=ROUND_HALF_UP)
    return format(q,'f')+'e%+03d'%e
def num():
    k=R.randrange(4)
    if k==0: return repr(rf())
    if k==1:
        x=abs(rf()); y=struct.unpack('<d',struct.pack('<Q',min(bits(x)+1,0x7fefffffffffffff)))[0]
        return format((Decimal(x)+Decimal(y))/2,'e')[:R.choice([800,20,18,19,40])]
    if k==2: return ''.join(R.choice('0123456789') for _ in range(R.randrange(1,40)))+R.choice(['','.','.5','e5','e-400','e400','E+3','e','.e1','_1','e+'])
    return ''.join(R.choice('0159+-.eE _nifx') for _ in range(R.randrange(0,7)))
A='ab aé\nß\r\t, İx'
S=lambda n=9:''.join(R.choice(A) for _ in range(R.randrange(n)))
def osa(a,b):
    a,b=a.encode(),b.encode();d={}
    for i in range(-1,len(a)): d[i,-1]=i+1
    for j in range(-1,len(b)): d[-1,j]=j+1
    for i in range(len(a)):
        for j in range(len(b)):
            c=a[i]!=b[j];d[i,j]=min(d[i-1,j]+1,d[i,j-1]+1,d[i-1,j-1]+c)
            if i and j and a[i]==b[j-1] and a[i-1]==b[j]: d[i,j]=min(d[i,j],d[i-2,j-2]+1)
    return d[len(a)-1,len(b)-1]
b8=lambda s:s.encode()
def short(x):
    s=repr(x);n=Decimal(s);sg='-' if s[0]=='-' else '';t=n.as_tuple();dg=''.join(map(str,t.digits)).rstrip('0') or '0'
    if x==0:return sg+'0.0'
    e=n.adjusted()
    if -4<=e<16:
        r=format(abs(n),'f'); r=(r.rstrip('0') if '.' in r else r); return sg+(r+'0' if r.endswith('.') else r if '.' in r else r+'.0')
    return sg+dg[0]+('.'+dg[1:] if len(dg)>1 else '')+'e%d'%e
q=[]
for _ in range(N):
    x=rf();d=R.randrange(19)
    q+=[('fixed',str(bits(x)),str(d),'',fixed(x,d,ROUND_HALF_UP)),('even',str(bits(x)),str(d),'',fixed(x,d,ROUND_HALF_EVEN)),('sci',str(bits(x)),str(d),'',sci(x,d)),('short',str(bits(x)),'','',short(x))]
    c=short(x); q.append(('compact',str(bits(x)),'','',c[:-2] if c.endswith('.0') else c))
    s=num()
    ok=re.fullmatch(r'[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?',s)
    q.append(('parse',s,'','',str(bits(float(s))) if ok else str(bits(float('inf'))) if s=='inf' else 'bad'))
    j=re.fullmatch(r'-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?',s.strip(' '))
    q.append(('json',s,'','',str(bits(float(s))) if j and abs(float(s))!=float('inf') else 'bad'  # Blood's JSON has no infinity
))
    i=''.join(R.choice('0129+- _') for _ in range(R.randrange(0,5))) if R.random()<.7 else str(R.choice([2**63,-2**63,-2**63-1,2**63-1,2**64]))
    v=re.fullmatch(r'[+-]?\d+',i); q.append(('int',i,'','',str(int(i)) if v and -2**63<=int(i)<2**63 else 'bad'))
    a,b,c=S(),S(3),S(3)
    q+=[('find',a,b,'',str(b8(a).find(b8(b)) if b in a else 999)),('rfind',a,b,'',str(b8(a).rfind(b8(b)) if b in a else 999)),('count',a,b,'',str(a.count(b) if b else 0)),('replace',a,b,c,a.replace(b,c) if b else a),('words',a,'','','|'.join(re.findall(r'[^ \t\n\r\f\v]+',a)))]
    if b: q+=[('split',a,b,'','|'.join(a.split(b))),('splitn',a,b,'','|'.join(a.split(b,1)))]
    q.append(('dl',a,S(),'',None)); q[-1]=q[-1][:4]+(str(osa(a,q[-1][2])),)
open('in.txt','w').write(''.join(f"{o} {b8(a).hex()} {b8(b).hex()} {b8(c).hex()}\n" for o,a,b,c,_ in q))
p=subprocess.run('./text',capture_output=True,text=True)
if p.returncode: print(p.returncode,p.stderr[:600])
out=open('out.txt').read().split('\n')[:-1]
from collections import Counter,defaultdict
bad=Counter();ex=defaultdict(list)
print(len(q),len(out))
for t,o in zip(q,out):
    g=bytes.fromhex(o).decode()
    if g!=t[4]:
        bad[t[0]]+=1
        if len(ex[t[0]])<6: ex[t[0]].append((t[1] if t[0] not in('fixed','even','sci','short','compact') else repr(fl(int(t[1]))),t[2],t[3],'got',g,'want',t[4]))
for k in bad:
    print('##',k,bad[k]); [print('  ',repr(e)[:260]) for e in ex[k]]
cs=open('cases.txt').read().split('\n')[:-1]
n=0;chars=[c for c in range(0x110000) if not 0xd800<=c<0xe000]
print('unicode',unicodedata.unidata_version,len(cs))
for c,l in zip(chars,cs):
    lo,up=(bytes.fromhex(x).decode() for x in l.split(' '));s=chr(c)
    if unicodedata.name(s,'') and ((len(s.lower())==1 and s.lower()!=s and lo!=s.lower()) or (len(s.upper())==1 and s.upper()!=s and up!=s.upper())):
        n+=1
        if n<8: print(hex(c),ascii(s.lower()),ascii(lo),ascii(s.upper()),ascii(up),unicodedata.name(s,'?'))
print('case differences',n)
