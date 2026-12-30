"""Turns the ports measured for the README into data/ for the page. The paths are the ones they were measured in."""
import json,textwrap,re,glob,os,subprocess,ast,sys
OUT,SOURCES=sys.argv[1:3] # the downloaded artifacts of the coverage workflow, and a folder for the projects' sources
HERE=os.path.dirname(os.path.abspath(__file__))
P=[]
for r in json.load(open(HERE+'/../bench/coverage/projects.json')):
    lang=r['name'].split('-')[0]; at=f"{SOURCES}/{r['name']}"
    # Go's standard library: bench/coverage/gostd.py makes the folder that was measured out of src.
    drafts=sorted(glob.glob(f"{OUT}/{r['name']}/*.draft.txt"))
    if drafts and not os.path.exists(at):
        subprocess.run(['git','init','-q',at],check=True); subprocess.run(['git','-C',at,'fetch','-q','--depth','1','https://github.com/'+r['repository'],r['commit']],check=True); subprocess.run(['git','-C',at,'checkout','-q','FETCH_HEAD'],check=True)
    for d in drafts:
        part=os.path.basename(d)[:-10]; inside='/'.join(x for x in (r['folder'].strip('.'),part if r['split'] else '') if x)
        P.append((d[:-10],f'{at}/{inside}'.rstrip('/'),lang,r['repository'],f"https://github.com/{r['repository']}/blob/{r['commit']}/{'src' if r['repository']=='golang/go' else inside}".rstrip('/'),part if r['split'] else ''))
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
    if lang in('rust','go'):
        # A method: its type comes first.
        m=re.match(r'^([A-Za-z]\w*?)_([A-Za-z_]\w*)$',name) if lang=='go' else re.match(r'^([A-Z]\w*?)_([a-z_]\w*)$',name)
        if m: of,name=m[1],m[2]
    ext={'python':'.py','go':'.go','typescript':'.ts','rust':'.rs'}[lang]
    if lang=='python':
        for p in (f"{src}/{mod.replace('.','/')}.py",f"{src}/{mod.replace('.','/')}/__init__.py"):
            if os.path.exists(p):
                t=text(p)
                tree=ast.parse(t).body
                # A method is known by its class's name in front.
                all_=[(n.name,n) for n in tree if isinstance(n,ast.FunctionDef)]+[(f'{c.name}_{n.name}',n) for c in tree if isinstance(c,ast.ClassDef) for n in c.body if isinstance(n,ast.FunctionDef)]
                for full,n in all_:
                    if full==name:
                        doc=ast.get_docstring(n,clean=False) is not None
                        L=t.split('\n'); a=min([n.lineno,*(d.lineno for d in n.decorator_list)])-1
                        body=L[a:n.end_lineno]
                        if doc:
                            e=n.body[0]; body=L[a:e.lineno-1]+L[e.end_lineno:n.end_lineno]
                        return '\n'.join(body),os.path.relpath(p,src),n.lineno
        return None
    c=[]
    m=mod.replace('::','/').replace('.','/')
    way=re.match(r'^([A-Z]\w*?)_(\w+)$',name) if lang=='typescript' else None
    if way and os.path.exists(f'{src}/{m}.ts'):
        p=f'{src}/{m}.ts'; t=text(p); head=re.search(rf'^(?:export )?(?:default )?(?:abstract )?class {way[1]}\b',t,re.M)
        if head:
            start=t.find('{',head.start()); own='constructor' if way[2]=='new' else re.escape(way[2]); inside=t[start:braces(t,start)]
            x=re.search(rf'^[ \t]+(?:(?:public|private|protected|static|override|get|set) )*{own}(?:<[^\n(]*>)?\([^;]*?\{{',inside,re.M|re.S)
            if x:
                i=start+x.start(); return t[i:braces(t,start+x.end()-1)].rstrip(),os.path.relpath(p,src),t[:i].count('\n')+1
    for p in glob.glob(f'{src}/**/*{ext}',recursive=True):
        if '_test' in p or '.test.' in p or 'node_modules' in p: continue
        r=os.path.relpath(p,src)[:-len(ext)]
        score=(r==m)*3+(r.endswith(m))*2+(os.path.dirname(r)==m)+(os.path.basename(os.path.dirname(r))==m.split('/')[-1])+(m in r)
        rx={'go':(rf'^func \(\w* ?\*?{of}(?:\[[^\]]*\])?\) {re.escape(name)}\(' if of else rf'^func {re.escape(name)}[\[(]'),'rust':rf'^\s*(?:pub(?:\([a-z]+\))? )?(?:const |unsafe )*fn {re.escape(name)}\b[^;{{]*\{{','typescript':rf'^(?:export )?(?:default )?(?:function {re.escape(name)}\b|(?:const|let) {re.escape(name)}\b)'}[lang]
        for x in re.finditer(rx,text(p),re.M):
            s2=score
            if of and lang=='rust':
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
    for p in glob.glob(f'{root}.port/src/**/*.blood',recursive=True):
        if os.path.basename(p) in('app.blood','paint.blood','py.blood','libm.blood','golang.blood','ecma.blood','rust.blood','wide.blood','given.blood'): continue
        t=text(p)
        for x in re.finditer(rf'^pub fn {re.escape(fn)}_?\(',t,re.M):
            r=os.path.relpath(p,root+'.port/src')[:-6]; m=re.sub(r'[^a-z0-9]+','_',snake(mod)); score=(re.sub(r'[^a-z0-9]+','_',r)==m)*3+(m.endswith(re.sub(r'[^a-z0-9]+','_',r)))
            c.append((score,p,x.start()))
    if not c: return None
    s,p,i=max(c); t=text(p); e=t.find('\n}\n',i)+2
    while t[e:].startswith(f'\n\n/// Part of '): e=t.find('\n}\n',e+2)+2
    return t[i:e]
out=[];code={}
for k,(root,src,lang,proj,url,_) in enumerate(P):
    # What differs on the second look isn't red.
    later=set(re.findall(r'^✗ (\S+)',open(root+'.check.txt').read(),re.M)) if os.path.exists(root+'.check.txt') else set()
    miss=[0,0];n=0
    for l in open(root+'.draft.txt'):
        m=re.match(r'^(█|░|▒|▓) (\S+) +(.*)$',l)
        if not m: continue
        st={'█':1,'▒':2,'▓':2,'░':0}[m[1]]; key=m[2]; mod,_,name=key.rpartition('.')
        if '::' in key and lang=='rust': mod,_,name=key.replace('::','.').rpartition('.')
        if key in later: st=0; m=(l,'',key,'differs from the original on a second look')
        o=original(lang,src,mod,name); b=port(root,mod,name) if st==1 else None
        if not o: miss[0]+=1
        if st==1 and not b: miss[1]+=1
        why=re.sub(r'^drafted, (not checked: )?','',m[3].strip())[:220]
        i=len(out); n+=1
        out.append([name,st,(o[0].count('\n')+1) if o else 6,k,why,(o[1]+f'#L{o[2]}') if o else ''])
        code[i]=[textwrap.dedent(o[0]) if o else '',b or '']
    print(os.path.basename(root),n,'missing original/port',miss)
D=HERE+'/public/data'; os.makedirs(D,exist_ok=True)
for old in glob.glob(D+'/code-*.json'): os.remove(old)
proj=[{'lang':l,'project':p,'folder':f,'url':u} for r,s,l,p,u,f in P]
json.dump({'projects':proj,'functions':out},open(D+'/wall.json','w'),separators=(',',':'),ensure_ascii=False)
for k in range(len(P)):
    json.dump({i:code[i] for i,f in enumerate(out) if f[3]==k},open(f'{D}/code-{k}.json','w'),separators=(',',':'),ensure_ascii=False)
from collections import Counter
print(len(out),Counter(f[1] for f in out),{p:sum(1 for f in out if P[f[3]][3]==p and f[1]==1) for p in {x[3] for x in P}}); os.system(f'du -ch {D}/* | tail -1')
