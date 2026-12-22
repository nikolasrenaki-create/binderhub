#!/usr/bin/env python3
"""Private trial: match our printings to Cardmarket products (EUR trend price). Nothing here feeds the site yet.

    python3 tools/cardmarket_match.py download            # price guides, product lists and the cross-check sources
    python3 tools/cardmarket_match.py onepiece [-v]       # match one game and print the coverage (-v: sets left out)

Everything read or written stays in .cardmarket/, which git ignores: Cardmarket's terms for reusing this data are not
confirmed, and this repository is public. Do not commit those files or the matches.

Cardmarket's product list has no set name, rarity or version, and lists many sets twice (English and Asian editions,
first and later editions). A printing gets a price only when the evidence is clear, otherwise none:
  1. set -> expansion, one to one: the same cards on both sides; between several editions, the one whose prices are
     clearly nearest to the reference prices (TCGplayer, used only as a cross-check).
  2. card -> product: the only product of that card; or by collector order where Cardmarket lists the set in that
     order; or, for several versions of a card, by price when the versions are far enough apart.
  3. a card over 5 EUR whose price is more than 4 times off the reference is held back (gaps in out_<game>.json).
"""
import collections, html, json, math, os, re, statistics as st, sys, time, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalogue_lib as L

WORK = os.path.join(L.ROOT, ".cardmarket")
os.makedirs(WORK, exist_ok=True); os.chdir(WORK)
S = "cm/"

def cm(n):
    P=json.load(open(S+f'products_singles_{n}.json'))['products'];G={x['idProduct']:x for x in json.load(open(S+f'price_guide_{n}.json'))['priceGuides']}
    E=collections.defaultdict(list)
    for x in P:
        x['name']=html.unescape(x['name']);x['g']=G.get(x['idProduct'],{});E[x['idExpansion']].append(x)
    for v in E.values(): v.sort(key=lambda x:x['idProduct'])
    return E

FX=.87
def nn(s):
    s=unicodedata.normalize('NFKD',s.replace('δ','delta').replace('☆','star').replace('★','star').replace('&','and')).encode('ascii','ignore').decode().lower()
    return re.sub(r'[^a-z0-9]','',s)
NO=re.compile(r'\(([A-Z]+\d*-[A-Z]*\d+)\)')
def pct(x):
    g=x['g'];t=g.get('trend') or None
    if 'fw' in x:      # Dragon Ball: foil-only cards have their price in the foil columns
        f=g.get('trend-foil') or None
        if f and (not t or (g.get('low') and g.get('low')==g.get('low-foil') and g['low']>.5)): return f
    return t
SKIP={'baseset','jungle','fossil'}
def refs_tcg(c):
    """(norm name, number, rarity) -> price, private cross-check"""
    out=collections.defaultdict(list)
    for g in json.load(open(f'tcg/{c}-groups.json'))['results']:
        try: P=json.load(open(f"tcg/{c}-{g['groupId']}-products.json"))['results'];R=json.load(open(f"tcg/{c}-{g['groupId']}-prices.json"))['results']
        except Exception: continue
        pr=collections.defaultdict(dict)
        for x in R:
            if x.get('marketPrice'): pr[x['productId']][x['subTypeName']]=x['marketPrice']
        for p in P:
            e={d['name']:d['value'] for d in p.get('extendedData') or []}
            if e.get('Number') and pr.get(p['productId']):
                s=pr[p['productId']]
                v=s.get('Normal') or s.get('Holofoil') or s.get('Unlimited') or s.get('1st Edition') or min(s.values())
                out[g['groupId']].append((p['name'],e['Number'],e.get('Rarity') or '',v,g))
    return out
def ours(game):
    d,r=L.read(game);
    if game in('onepiece','dbsfw'):
        for x in r: x['id']=x['number'];x['ref']=x['price'] and x['price']*FX
    elif game=='dbsm':
        for x in r: x['id']=nn(x['name'].split(' // ')[0]);x['ref']=x['price'] and x['price']*FX
    elif game=='yugioh':
        T={}
        for g,l in refs_tcg(2).items():
            for n,no,ra,v,_ in l: T.setdefault((no.strip(),nn(ra.replace('Prismatic','').replace(' / Short Print',''))),[]).append(v)
        for x in r:
            x['id']=nn(x['name']);v=T.get((x['number'],nn(x['rarity'])));
            x['ref']=(st.median(v) if v else x['price']);x['ref']=x['ref'] and x['ref']*FX
    elif game=='pokemon':
        at={}
        for f in json.load(open('pkm/sets.json')):
            for c in json.load(open(f"pkm/{f['id']}.json")): at[c['images']['small'].replace('https://images.pokemontcg.io/','')]=[a['name'] for a in (c.get('attacks') or [])+(c.get('abilities') or [])]
        T={};
        for g,l in refs_tcg(3).items():
            for n,no,ra,v,_ in l: T.setdefault((nn(re.sub(r'\(.*|\s-\s.*','',n)),no.split('/')[0].lstrip('0'),no.split('/')[1].lstrip('0') if '/' in no else ''),[]).append((v,g,_['name']))
        SM={s['name']:s for s in json.load(open('pkm/sets.json'))}
        for x in r:
            x['id']=nn(re.sub(r'\s*δ','',x['name']))+'|'+'+'.join(sorted(nn(a) for a in at.get(x['img'],[])))
            s=SM.get(x['set_name'],{});l=T.get((nn(x['name']),x['number'].lstrip('0'),str(s.get('printedTotal'))),[]) or [t for t in T.get((nn(x['name']),x['number'].lstrip('0'),''),[]) if nn(x['set_name']) in nn(t[2])]
            x['ref']=l[0][0]*FX if len({t[1] for t in l})==1 else None
    return d,r
def prods(game):
    n={'onepiece':18,'dbsfw':13,'dbsm':13,'yugioh':3,'pokemon':6}[game];E=cm(n);O={}
    for e,v in E.items():
        for x in v:
            nm=x['name']
            if n==18: m=NO.search(nm);x['id']=m[1] if m else None
            elif n==13:
                fw='[Fusion World]' in nm or 'Fusion World' in nm
                x['fw']=fw
                if fw: m=NO.search(nm);x['id']=m[1] if m else None
                else: x['id']=nn(nm.split(' // ')[0].split(' / ')[0])
            elif n==3: x['id']=nn(re.sub(r'\s*\((V\.\d|.*Rare.*)\)\s*$','',nm))
            else:
                m=re.match(r'(.*?)\s*(?:\[(.*)\])?\s*$',nm);x['id']=nn(re.sub(r'\s*δ Delta Species| \[M\]| \[F\]|\s+Lv\.\s*\d+','',m[1]).replace('Imposter','Impostor'))+'|'+'+'.join(sorted(nn(a) for a in (m[2] or '').split('|') if nn(a) and nn(a) not in SKIP))
        if n==13: v=[x for x in v if x['fw']==(game=='dbsfw')]
        if n==6: v=[x for x in v if 'Code Card' not in x['name']]
        if v:O[e]=v
    return O
def grp(l):
    o=collections.defaultdict(list)
    for x in l:
        if x['id']: o[x['id']].append(x)
    return o
def rank(v):
    o=sorted(range(len(v)),key=lambda i:v[i]);r=[0]*len(v)
    for k,i in enumerate(o): r[i]=k
    return r
def dist(a,b):
    """how far this expansion's prices are from the reference: mean |log gap| for dearer cards and for all, rank correlation"""
    al=[];hi=[];U=[];W=[]
    for k in a:
        if k in b and len(a[k])==len(b[k]):
            p=[x['ref'] for x in a[k]];q=[pct(y) for y in b[k]]
            if all(p) and all(q):
                for u,w in zip(sorted(p),sorted(q)):
                    z=min(abs(math.log(w/u)),2);al.append(z);U.append(u);W.append(w)
                    if u>=3: hi.append(z)
    if len(al)<8: return None
    return dict(all=st.mean(al),hi=st.mean(hi) if len(hi)>=6 else None,rho=st.correlation(rank(U),rank(W)),bias=st.median(math.log(w/u) for u,w in zip(U,W)))
def run(game):
    d,r=ours(game);E=prods(game)
    S=collections.OrderedDict()
    for x in r: S.setdefault((x['set'],x['set_name']),[]).append(x)
    if game=='yugioh':   # regional codes (LOB-001, LOB-E001, LOB-EN001) are one Cardmarket product: only the main code is matched
        for k,l in S.items():
            reg=lambda x:(re.match(r'.*-([A-Z]*)\d',x['number']) or [0,''])[1]
            c=collections.Counter(reg(x) for x in l);main='EN' if c.get('EN',0)>=.3*len(l) else c.most_common(1)[0][0]
            nos=grp(l)
            for x in l: x['regional']=reg(x)!=main and any(reg(y)==main and y['rarity']==x['rarity'] for y in nos[x['id']])
    ga={k:grp([x for x in l if not x.get('regional')]) for k,l in S.items()};gb={e:grp(v) for e,v in E.items()}
    inv=collections.defaultdict(set)
    for e,g in gb.items():
        for i in g: inv[i].add(e)
    res={}
    for k,a in ga.items():
        na=sum(map(len,a.values()));cnt=collections.Counter(e for i in a for e in inv[i]);C=[]
        for e,c in cnt.items():
            ca=c/len(a);cb=c/len(gb[e])
            if ca<.5 : continue
            inter=sum(min(len(a[i]),len(gb[e][i])) for i in a if i in gb[e]);f=2*inter/(na+len(E[e]))
            C.append(dict(e=e,ca=ca,cb=cb,f=f,D=dist(a,gb[e])))
        C.sort(key=lambda c:-c['f']);res[k]=C
    pick={}
    for k,C in res.items():
        V=[c for c in C if c['ca']>=.8 and c['cb']>=.6 and c['f']>=.6]
        if not V: pick[k]=(None,'no matching expansion');continue
        top=max(c['f'] for c in V);R=[c for c in V if c['f']>=top-.12];full=lambda c:c['ca']>=.9 and c['cb']>=.85
        if len(R)==1:
            c=R[0];D=c['D']
            if D and ((D['hi'] or D['all'])<=.6 or (full(c) and D['rho']>=.55 and abs(D['bias'])<math.log(3))): pick[k]=(c,'one edition, prices agree')
            elif D: pick[k]=(None,'prices disagree')
            elif full(c) and len(ga[k])>=8: pick[k]=(c,'one edition, content only')
            else: pick[k]=(None,'too little evidence')
            continue
        if not all(c['D'] for c in R): pick[k]=(None,'several editions, too few prices to choose');continue
        useh=all(c['D']['hi'] is not None for c in R)
        sc=lambda c:c['D']['all']+(c['D']['hi'] if useh else c['D']['all'])
        R.sort(key=sc);b,n=R[0],R[1]
        good=sc(b)<=1.2 or (full(b) and b['D']['rho']>=.55 and sc(b)<=1.7)
        if good and sc(n)-sc(b)>=max(.2,.2*sc(b)) and (not useh or b['D']['hi']<=min(c['D']['hi'] for c in R)+.01): pick[k]=(b,'edition by price')
        else: pick[k]=(None,'several editions, prices too close' if good else 'prices disagree')
    use=collections.defaultdict(list)
    for k,(c,w) in pick.items():
        if c: use[c['e']].append(k)
    for e,ks in use.items():
        if len(ks)>1:
            ks.sort(key=lambda k:-pick[k][0]['f'])
            keep=pick[ks[0]][0]['f']-pick[ks[1]][0]['f']>.12
            for k in ks[1 if keep else 0:]: pick[k]=(None,'expansion claimed by two sets')
    M={};why=collections.Counter();gaps=[]
    for k,l in S.items():
        c,w=pick[k]
        for x in l:
            if x.get('regional'): why['regional code']+=1
        if not c:
            why[w]+=sum(not x.get('regional') for x in l);continue
        a=ga[k];b=gb[c['e']]
        if game=='pokemon':
            lb=[i for i in b if i not in a];la=[i for i in a if i not in b]
            for i in la:
                n,mv=i.split('|');mv=set(mv.split('+'))-{''}
                h=[j for j in lb if j.split('|')[0]==n and (lambda t:len(t&mv)/max(1,len(t|mv))>=.5 or (not t and not mv))(set(j.split('|')[1].split('+'))-{''})]
                o=[j for j in la if j.split('|')[0]==n]
                if len(h)==1 and len(o)==1: b[i]=b[h[0]]
        # does Cardmarket list this set in collector order?
        num=lambda x:int((re.findall(r'\d+',x['number']) or [0])[-1])
        seq=[num(a[i][0]) for i in sorted((i for i in a if len(a[i])==1==len(b.get(i,[]))),key=lambda i:b[i][0]['idProduct'])]
        mono=len(seq)>=15 and sum(p<q for p,q in zip(seq,seq[1:]))/(len(seq)-1)>=.97
        for i,A in a.items():
            B=b.get(i,[])
            def put(x,y,how):
                t=pct(y)
                if x['ref'] and t and max(x['ref'],t)>5 and abs(math.log(t/x['ref']))>math.log(4):
                    gaps.append((game,x['key'],x['name'],round(x['ref'],2),t,y['idProduct'],how));why['big gap, held back']+=1;return
                M[x['key']]=(y['idProduct'],t,how);why[how if t else 'matched, no trend price']+=1
            if not B: why['card not in expansion']+=len(A);continue
            if len(A)==len(B)==1: put(A[0],B[0],'single');continue
            if len(A)==len(B) and mono and len({num(x) for x in A})==len(A):
                pr=list(zip(sorted(A,key=num),B))
                if all(not(x['ref'] and pct(y)) or abs(math.log(pct(y)/x['ref']))<math.log(4) or max(x['ref'],pct(y))<1 for x,y in pr):
                    for x,y in pr: put(x,y,'collector order')
                    continue
            left=list(A)
            if len(A)==len(B) and all(x['ref'] for x in A) and all(pct(y) for y in B):
                P=sorted(A,key=lambda x:x['ref']);Q=sorted(B,key=pct)
                g=lambda s,f:[f(s[j+1])/f(s[j]) for j in range(len(s)-1)]
                gp=[9]+g(P,lambda x:x['ref'])+[9];gq=[9]+g(Q,pct)+[9]
                for j,(x,y) in enumerate(zip(P,Q)):
                    if min(gp[j],gp[j+1])>=1.8 and min(gq[j],gq[j+1])>=1.8 and abs(math.log(pct(y)/x['ref']))<math.log(3.2):
                        put(x,y,'version by price');left.remove(x)
            elif len(A)!=len(B):
                z=lambda x,y:abs(math.log(pct(y)/x['ref'])) if x['ref'] and pct(y) else None
                if all(x['ref'] for x in A) and all(pct(y) for y in B):
                    for x in A:
                        n=sorted(B,key=lambda y:z(x,y));m=sorted(A,key=lambda t:z(t,n[0]))
                        if z(x,n[0])<math.log(1.7) and (len(n)<2 or z(x,n[1])>math.log(3)) and m[0] is x and (len(m)<2 or z(m[1],n[0])>math.log(3)): put(x,n[0],'version by price');left.remove(x)
            why['version unclear']+=len(left)
    return d,r,S,res,pick,M,why,gaps

def download():
    """Fresh copies of everything (a few requests at a time)."""
    ua = {"User-Agent": "BinderhubCatalogue/0.1"}
    def get(url, path):
        for a in range(4):
            try:
                b = urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=90).read()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f: f.write(b)
                time.sleep(.1); return path
            except Exception as e:
                err = e; time.sleep(2 * (a + 1))
        sys.exit(f"could not download {url}: {err}")
    cm_ = "https://downloads.s3.cardmarket.com/productCatalog"
    pk = "https://raw.githubusercontent.com/PokemonTCG/pokemon-tcg-data/master"
    jobs = [(f"{cm_}/{a}/{b}_{n}.json", f"cm/{b}_{n}.json") for n in (3, 6, 13, 18) for a, b in (("priceGuide", "price_guide"), ("productList", "products_singles"))]
    jobs += [(f"{pk}/cards/en/{s['id']}.json", f"pkm/{s['id']}.json") for s in json.load(open(get(f"{pk}/sets/en.json", "pkm/sets.json")))]
    for c in (2, 3):
        for g in json.load(open(get(f"https://tcgcsv.com/tcgplayer/{c}/groups", f"tcg/{c}-groups.json")))["results"]:
            jobs += [(f"https://tcgcsv.com/tcgplayer/{c}/{g['groupId']}/{k}", f"tcg/{c}-{g['groupId']}-{k}.json") for k in ("products", "prices")]
    with ThreadPoolExecutor(4) as ex: list(ex.map(lambda j: get(*j), jobs))
    print(len(jobs), "files downloaded")


if __name__=='__main__':
    if sys.argv[1:]==['download']: download(); sys.exit()
    if len(sys.argv)<2: sys.exit(__doc__)
    g=sys.argv[1];d,r,S,res,pick,M,why,gaps=run(g)
    pr={k for k,v in M.items() if v[1]}
    hi=[x for x in r if x['ref'] and x['ref']>5]
    out=[f"## {g}: {len(pr)}/{len(r)} rows priced ({len(pr)/len(r):.0%}); was {sum(1 for x in r if x['price'])}; >5EUR ref {sum(x['key'] in pr for x in hi)}/{len(hi)}; sets {sum(1 for c,_ in pick.values() if c)}/{len(S)}; ref known {sum(1 for x in r if x['ref'])}",str(dict(why.most_common()))]
    z=[abs(math.log(M[x['key']][1]/x['ref'])) for x in hi if x['key'] in pr]
    if z: out.append(f"  >5EUR: median gap x{math.exp(st.median(z)):.2f}, over x2: {sum(t>math.log(2) for t in z)}, gaps held {len(gaps)}")
    by=collections.defaultdict(list)
    for x in hi:
        if x['key'] in pr: by[pick[(x['set'],x['set_name'])][1]+' / '+M[x['key']][2]].append(abs(math.log(M[x['key']][1]/x['ref'])))
    for k,v in by.items(): out.append(f"     {k}: {len(v)} cards >5, median x{math.exp(st.median(v)):.2f}, over x2 {sum(t>math.log(2) for t in v)/len(v):.0%}")
    if '-v' in sys.argv:
        for k,(c,w) in pick.items():
            if not c: out.append(f"  - {k} {len(S[k])} {w} "+str([(q['e'],round(q['ca'],2),round(q['cb'],2),round(q['f'],2),q['D'] and tuple(v and round(v,2) for v in q['D'].values())) for q in res[k][:3]]))
    print('\n'.join(out));json.dump(dict(M=M,gaps=gaps,why=why,pick={'~'.join(k):(c and c['e'],w) for k,(c,w) in pick.items()}),open(f'out_{g}.json','w'))
