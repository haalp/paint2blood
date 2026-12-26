"""Turns the ports measured for the README into data/ for the page. The paths are the ones they were measured in."""
import json,textwrap,re,glob,os,subprocess,ast,sys
MEAS=open('/tmp/meas_dir').read().strip()
G='https://github.com/'
P=[*( (f'{MEAS}/{d}',f'/tmp/algo/{d}','python','TheAlgorithms/Python',G+'TheAlgorithms/Python/blob/9059f70e80e3be3c987b9e7c20d63f5053b0d440/'+d) for d in 'maths conversions strings bit_manipulation dynamic_programming boolean_algebra searches'.split()),
 *( (f'/tmp/wall/go-{d}',f'/tmp/gowork/algos/{d}','go','TheAlgorithms/Go',G+'TheAlgorithms/Go/blob/5ba447ec5ff3d1213de65b92e726ee74c5d5cc19/'+d) for d in 'math strings dynamic conversion'.split()),
 ('/tmp/wall/ts-es-toolkit','/tmp/tsw/est/src','typescript','es-toolkit',G+'toss/es-toolkit/blob/e37c4e76296699ac43204c732acedf4cd23ad1ba/src'),
 ('/tmp/wall/ts-algo','/tmp/tsw/algo','typescript','TheAlgorithms/TypeScript',G+'TheAlgorithms/TypeScript/blob/19b4ced/'),
 ('/tmp/wall/rs-algo','/tmp/rs/algo','rust','TheAlgorithms/Rust',G+'TheAlgorithms/Rust/blob/976f1cd/'),
 ('/tmp/wall/rs-chrono','/tmp/crates/chrono/src','rust','chrono',G+'chronotope/chrono/blob/e7742ad343abc486d11655b2b8e1a6520e6e82ec/src'),
 ('/tmp/wall/rs-memchr','/tmp/crates/memchr/src','rust','memchr',G+'BurntSushi/memchr/blob/9a179612d1a534ccd33546b9b21b44cc4ab3dfa6/src'),
 ('/tmp/wall/rs-rust-base64','/tmp/crates/rust-base64/src','rust','base64',G+'marshallpierce/rust-base64/blob/fe14bcf8e9c5ff6921926297a0783e8a24914632/src')]
snake=lambda n:re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])','_',n).lower()
files={}
def text(p):
    if p not in files: files[p]=open(p,encoding='utf8',errors='replace').read()
    return files[p]
def braces(t,i):
    d=0;q=''
    k=i
    while k<len(t):
        c=t[k]
        if q:
            if c=='\\' and q!='`r': k+=1
            elif c==q: q=''
        elif c in '"`' : q=c
        elif c=='{': d+=1
        elif c=='}':
            d-=1
            if d==0: return k+1
        k+=1
    return len(t)
def original(lang,src,mod,name):
    of=''
    if lang=='rust':
        # A method: its type comes first.
        m=re.match(r'^([A-Z]\w*?)_([a-z_]\w*)$',name)
        if m: of,name=m[1],m[2]
    ext={'python':'.py','go':'.go','typescript':'.ts','rust':'.rs'}[lang]
    if lang=='python':
        for p in (f"{src}/{mod.replace('.','/')}.py",f"{src}/{mod.replace('.','/')}/__init__.py"):
            if os.path.exists(p):
                t=text(p)
                for n in ast.parse(t).body:
                    if isinstance(n,ast.FunctionDef) and n.name==name:
                        doc=ast.get_docstring(n,clean=False) is not None
                        L=t.split('\n'); a=min([n.lineno,*(d.lineno for d in n.decorator_list)])-1
                        body=L[a:n.end_lineno]
                        if doc:
                            e=n.body[0]; body=L[a:e.lineno-1]+L[e.end_lineno:n.end_lineno]
                        return '\n'.join(body),os.path.relpath(p,src),n.lineno
        return None
    c=[]
    m=mod.replace('::','/').replace('.','/')
    for p in glob.glob(f'{src}/**/*{ext}',recursive=True):
        if '_test' in p or '.test.' in p or 'node_modules' in p: continue
        r=os.path.relpath(p,src)[:-len(ext)]
        score=(r==m)*3+(r.endswith(m))*2+(os.path.dirname(r)==m)+(os.path.basename(os.path.dirname(r))==m.split('/')[-1])+(m in r)
        rx={'go':rf'^func {re.escape(name)}\(','rust':rf'^\s*(?:pub(?:\([a-z]+\))? )?(?:const |unsafe )*fn {re.escape(name)}\b[^;{{]*\{{','typescript':rf'^(?:export )?(?:default )?(?:function {re.escape(name)}\b|(?:const|let) {re.escape(name)}\b)'}[lang]
        for x in re.finditer(rx,text(p),re.M):
            s2=score
            if of:
                heads=re.findall(r'^impl\b[^{]*',text(p)[:x.start()],re.M)
                s2+=4*bool(heads and re.search(rf'\b{of}\b',heads[-1]))
            c.append((s2,p,x.start()))
    if not c: return None
    s,p,i=max(c,key=lambda x:(x[0],-len(x[1])))
    t=text(p)
    if lang=='typescript':
        j=t.find('\n\n',i); b=t.find('{',i); e=braces(t,b) if 0<=b and (j<0 or b<j) else (j if j>0 else len(t))
        # a return type may hold braces: go on to the end of the declaration
        while t[e:e+1] not in ('\n','',';',',') and e<len(t): 
            nb=t.find('{',e)
            if nb<0 or '\n' in t[e:nb]: break
            e=braces(t,nb)
    else: e=braces(t,t.find('{',i))
    while t[i] in '\n': i+=1
    return t[i:e].rstrip(),os.path.relpath(p,src),t[:i].count('\n')+1
def port(root,mod,name):
    ns=None
    fn=snake(name)
    c=[]
    for p in glob.glob(f'{root}/src/**/*.blood',recursive=True):
        if os.path.basename(p) in('app.blood','paint.blood','py.blood','libm.blood','golang.blood','ecma.blood','rust.blood'): continue
        t=text(p)
        for x in re.finditer(rf'^pub fn {re.escape(fn)}_?\(',t,re.M):
            r=os.path.relpath(p,root+'/src')[:-6]; m=re.sub(r'[^a-z0-9]+','_',snake(mod)); score=(re.sub(r'[^a-z0-9]+','_',r)==m)*3+(m.endswith(re.sub(r'[^a-z0-9]+','_',r)))
            c.append((score,p,x.start()))
    if not c: return None
    s,p,i=max(c); t=text(p); e=t.find('\n}\n',i)+2
    while t[e:].startswith(f'\n\n/// Part of '): e=t.find('\n}\n',e+2)+2
    return t[i:e]
out=[];code={}
for k,(root,src,lang,proj,url) in enumerate(P):
    if not os.path.exists(root+'.draft'): print('missing',root); continue
    miss=[0,0];n=0
    for l in open(root+'.draft'):
        m=re.match(r'^(█|░|▒) (\S+) +(.*)$',l)
        if not m: continue
        st={'█':1,'▒':2,'░':0}[m[1]]; key=m[2]; mod,_,name=key.rpartition('.')
        if '::' in key and lang=='rust': mod,_,name=key.replace('::','.').rpartition('.')
        o=original(lang,src,mod,name); b=port(root,mod,name) if st==1 else None
        if not o: miss[0]+=1
        if st==1 and not b: miss[1]+=1
        why=re.sub(r'^drafted, (not checked: )?','',m[3].strip())[:220]
        i=len(out); n+=1
        out.append([name,st,(o[0].count('\n')+1) if o else 6,k,why,(o[1]+f'#L{o[2]}') if o else ''])
        code[i]=[textwrap.dedent(o[0]) if o else '',b or '']
    print(os.path.basename(root),n,'missing original/port',miss)
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),'public/data'); os.makedirs(D,exist_ok=True)
proj=[{'lang':l,'project':p,'folder':os.path.basename(s) if p!='es-toolkit' and s.count('/')>2 and l in('python','go') else '','url':u} for r,s,l,p,u in P]
json.dump({'projects':proj,'functions':out},open(D+'/wall.json','w'),separators=(',',':'),ensure_ascii=False)
for k in range(len(P)):
    json.dump({i:code[i] for i,f in enumerate(out) if f[3]==k},open(f'{D}/code-{k}.json','w'),separators=(',',':'),ensure_ascii=False)
from collections import Counter
print(len(out),Counter(f[1] for f in out),{p:sum(1 for f in out if P[f[3]][3]==p and f[1]==1) for p in {x[3] for x in P}}); os.system(f'du -ch {D}/* | tail -1')
