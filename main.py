import json
import math
import os
import re


S=set("a an the is are was were be been to of for from in on at and or as by with my me i we our you your it this that these those how what why when where should would can could do does did about any all so use using us its into has have had tell give please".split())
R=re.compile(r"[a-z0-9]+|[\u3400-\u9fff]")


def st(a):
    if len(a)>4 and a.endswith("ies"):
        return a[:-3]+"y"
    if len(a)>4 and a.endswith("ing"):
        return a[:-3]
    if len(a)>4 and a.endswith("ed"):
        return a[:-2]
    if len(a)>3 and a.endswith("s")and not a.endswith(("ss","us")):
        return a[:-1]
    return a


def tk(a,s=1):
    a=a.replace("\u0130","i\u0307")
    return[(st(t)if s else t)for t in R.findall(a.lower())if t not in S]


def nf(e):
    a=set()
    for c in e:
        for m in re.finditer(r"[A-Za-z0-9]+",c):
            d=m.group(0)
            if not d[0].isupper()or len(d)<2:
                continue
            k=m.start()-1
            while k>=0 and c[k]==" ":
                k-=1
            if k<0 or c[k]in ".!?":
                continue
            b=st(d.lower())
            if b in S or b=="not":
                continue
            a.add(b)
    return a


def dm(a,b,f):
    la,lb=len(a),len(b)
    if abs(la-lb)>f:
        return f+1
    c=list(range(lb+1))
    d=None
    for i in range(1,la+1):
        e=[i]+[0]*lb
        for j in range(1,lb+1):
            g=0 if a[i-1]==b[j-1]else 1
            e[j]=min(c[j]+1,e[j-1]+1,c[j-1]+g)
            if i>1 and j>1 and a[i-1]==b[j-2]and a[i-2]==b[j-1]:
                e[j]=min(e[j],(d[j-2]if d else 10**9)+1)
        d,c=c,e
    return c[lb]


def tr(a):
    b=[]
    for j in range(len(a)-1):
        if a[j]==a[j+1]:
            continue
        b.append(a[:j]+a[j+1]+a[j]+a[j+2:])
    return b


def ex(g,i,j):
    b={}
    for c in sorted(set(g)):
        if c in i:
            b[c]=(1,c)
            continue
        e=[]
        for a in i:
            if len(a)<4 or len(c)<4:
                continue
            h=[c]+tr(c)
            for d in h:
                if a.startswith(d)or d.startswith(a):
                    f=d if len(d)<len(a)else a
                    if f in j:
                        continue
                    if min(len(d),len(a))/max(len(d),len(a))>=0.6:
                        e.append((0,a))
                        break
            else:
                if len(c)>=6 and dm(c,a,1)<=1:
                    e.append((1,a))
        e.sort()
        for _,a in e[:3]:
            if a not in b or b[a][0]<0.7:
                b[a]=(.7,c)
    return[(v,w,q)for v,(w,q)in sorted(b.items())]


def at(d):
    return d.get("attributes")or{}


def na(x):
    return[str(x.get("canonical_name")or"").replace("_"," ")]+[str(c)for c in x.get("aliases")or[]]


def dt(d):
    return " ".join([d.get("content")or""]+na(at(d)))


def el(d,e,b):
    if d.get("owner")!=e:
        return False
    a=at(d)
    if(a.get("epistemic_status")or "")in("superseded","archived"):
        return False
    if a.get("superseded_by"):
        return False
    if a.get("resolved_at"):
        return False
    if a.get("type")=="open_question":
        return False
    if a.get("pinned"):
        return False
    c=a.get("scope")or[]
    if "user:universal" in c:
        return False
    if b and c and not set(c)&set(b):
        return False
    return True


def bm(q,r):
    d=[]
    h=[]
    c={}
    f=0
    for s in r:
        n=tk(s)
        d.append(n)
        f+=len(n)
        a={}
        for m in n:
            a[m]=a.get(m,0)+1
        h.append(a)
        for m in a:
            c[m]=c.get(m,0)+1
    b=len(r)
    k=(f/b)if b else 1
    j=[0]*b
    g=[set()for _ in range(b)]
    e=[set()for _ in range(b)]
    for l,o,p in q:
        df=c.get(l,0)
        if df==0:
            continue
        t=math.log(1+(b-df+.5)/(df+.5))
        for i,a in enumerate(h):
            tf=a.get(l,0)
            if tf:
                dl=len(d[i])
                j[i]+=o*t*tf*2.5/(tf+1.5*(.25+.75*dl/k))
                g[i].add(p)
                e[i].add(l)
    return j,g,e


def it(f):
    d=set()
    for e in na(at(f)):
        d.update(tk(e))
    return d


def sc(f,g):
    d=set()
    c=f
    while True:
        e=at(c)
        b=e.get("superseded_by")
        if isinstance(b,list):
            b=b[0]if b else None
        if not b or b in d:
            return None if c is f else c
        d.add(b)
        a=g.get(b)
        if a is None:
            return None
        c=a


def rv(ag):
    h=ag.get("request")or{}
    t=h.get("query")or ""
    ah=h.get("user")
    p=h.get("scope")or[]
    ab=h.get("budget")or{}
    af=ab.get("top_k")or 10
    if not t.strip():
        return[]
    u=tk(t)
    if{"open","question"}<=set(u):


        return[]
    c=ag.get("events")or[]
    a=[e for e in c if el(e,ah,p)]
    if not a:
        return[]
    ac={e.get("id"):e for e in c}
    d={e.get("id")for e in a}
    m=[dt(e)for e in c]
    aa=set()
    o=set()
    for ai in m:
        aa.update(tk(ai))
    for e in c:


        o.update(tk(e.get("content")or "",0))
    b,g,r=bm(ex(u,aa,o),m)
    z={e.get("id"):k for k,e in enumerate(c)}
    l=[]
    n=[]
    f=[]
    for e in a:
        k=z[e.get("id")]
        l.append(b[k])
        n.append(set(g[k]))
        f.append(set(r[k]))


    for ae in c:
        if ae.get("id")in d:
            continue
        x=sc(ae,ac)
        if x is None or x.get("id")not in d:
            continue
        j=next(i for i,e in enumerate(a)if e.get("id")==x.get("id"))
        k=z[ae.get("id")]
        if b[k]>l[j]:
            l[j]=b[k]
        n[j]|=g[k]
        f[j]|=r[k]
    q=sorted(
        (i for i,s in enumerate(l)if s>0),
        key=lambda i:(-l[i],a[i].get("sequence",i)),
    )
    if not q:
        return[]
    v={x for x in tk(t)if x in nf(m)}
    ak=[it(e)for e in a]
    for i in q[:3]:
        y=ak[i]
        if y and not(f[i]&y):
            continue
        if len(v)==1 and not v<=n[i]:
            continue
        if not v:
            ao=f[i]&y
            if ao and not any(sum(1 for ap in ak if aq in ap)==1 for aq in ao):
                continue
        return[a[j].get("id")for j in q[:af]]
    return[]


def main():
    d=os.environ.get("MAKEFUN_INPUT_DIR","/input")
    b=os.environ.get("MAKEFUN_OUTPUT_DIR","/output")
    f=sorted(n for n in os.listdir(d)if n.endswith(".in"))
    if not f:
        return 0
    a=f[0]
    e=os.path.join(b,a[:-3]+".out")
    try:
        with open(os.path.join(d,a),"r",encoding="utf-8")as fh:
            g=json.load(fh)
        c=rv(g)
    except Exception:
        c=[]
    os.makedirs(b,exist_ok=True)
    with open(e,"w",encoding="utf-8")as fh:
        fh.write(json.dumps(c))
    return 0


if __name__=="__main__":
    main()
_v2a=0
_v2b=0
_v2c=0
_v2d=0
_v2e=0
_v2f=0
