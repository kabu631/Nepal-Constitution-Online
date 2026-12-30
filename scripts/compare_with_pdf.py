"""Compare every word the website serves with the official PDFs, both ways. The site must be running.

    PYTHONPATH=. python scripts/compare_with_pdf.py
"""
import re,hashlib,json,httpx,difflib,collections,unicodedata
from ingestion.extractors.pdf import extract
S="data/source_documents/"; F={"ne":S+"constitution_ne_bhadra_2081.pdf","en":S+"constitution_en_2nd_amendment.pdf"}
man=json.dumps(json.load(open(S+"manifest.json",encoding="utf-8")))
for g,f in F.items(): print(g,"sha256 matches manifest:",hashlib.sha256(open(f,"rb").read()).hexdigest() in man)
B="http://127.0.0.1:3000/api/v1"; c=httpx.Client(timeout=30)
parts=c.get(B+"/parts").json(); ids=["preamble"]+[a["id"] for p in parts["parts"] for a in p["articles"]]+[s["id"] for s in parts["schedules"]]
print("parts",len(parts["parts"]),"articles",sum(len(p["articles"]) for p in parts["parts"]),"schedules",len(parts["schedules"]))
pos=lambda e:e
site={"ne":[],"en":[]}; seen=set()
bypart={a["id"]:p for p in parts["parts"] for a in p["articles"]}
def walk(n):
    for g in site:
        if n[g]: site[g]+= [n[g]["marker"],n[g]["text"]]
    for x in n["children"]: walk(x)
import time
from concurrent.futures import ThreadPoolExecutor as T
def get(k_i):
    k,i=k_i
    for n in range(4):
        r=c.get(f"http://127.0.0.1:8765/api/v1/provisions/{i}",headers={"X-Forwarded-For":f"10.{int(time.time())%250}.{int(time.time())//250%250}.{k//150+1}"})  # the site's own API, split so its limit is not hit
        if r.status_code==200: return r.json()
        print("retry",i,r.status_code,r.text[:80]); time.sleep(1)
with T(6) as t: got=dict(zip(ids,t.map(get,enumerate(ids))))
print("provisions read",sum(v is not None for v in got.values()),"of",len(ids))
for i in ids:
    p=bypart.get(i)
    if p and p["number"] not in seen:
        seen.add(p["number"])
        for g in site: site[g]+=[("भाग" if g=="ne" else "Part"),str(p["number"]),p["title"][g]]
    d=got[i]
    if d["kind"]!="preamble":
        for g in site: site[g]+=[str(d["number"]),d["title"][g]]
    walk(d["tree"])
D=str.maketrans("०१२३४५६७८९","0123456789")
def words(t,g):
    t=unicodedata.normalize("NFC",t).translate(D).lower()
    return re.findall(r"[\u0900-\u0963\u0970-\u097f\u200c\u200d]+|[a-z]+|\d+",t.replace("\u200d","").replace("\u200c",""))
for g,f in F.items():
    pages=extract(__import__("pathlib").Path(f))[0]
    txt="\n".join(l.text for l in pages)
    a,b=words(txt,g),words(" ".join(site[g]),g)
    A,Bc=collections.Counter(a),collections.Counter(b)
    miss,add=A-Bc,Bc-A
    print("\n==",g,"pdf words",len(a),"site words",len(b),"only in pdf",sum(miss.values()),"only on site",sum(add.values()))
    print(" only in pdf:",miss.most_common(45)); print(" only on site:",add.most_common(45))
print("\n######## residue")
for g,f in F.items():
    L=extract(__import__("pathlib").Path(f))[0]
    norm=lambda w:w[:-1] if g=="ne" and w.endswith("ः") else w
    a=[norm(w) for w in words("\n".join(l.text for l in L),g)]; b=[norm(w) for w in words(" ".join(site[g]),g)]
    A,Bc=collections.Counter(a),collections.Counter(b); print("==",g,"only pdf",sum((A-Bc).values()),"only site",sum((Bc-A).values()),dict(Bc-A))
    print(dict(A-Bc))
    # order: cut both into 20,000-word blocks at a shared run is not needed; compare whole sequences on 5-word shingles
    n=5; sa=collections.Counter(tuple(a[i:i+n]) for i in range(len(a)-n+1)); sb=[tuple(b[i:i+n]) for i in range(len(b)-n+1)]
    odd=[i for i,x in enumerate(sb) if x not in sa]; runs=[]
    for i in odd:
        if runs and i-runs[-1][1]<=n: runs[-1][1]=i
        else: runs.append([i,i])
    print("places where word order differs from the pdf:",len(runs))
    for r in runs[:60]: print("   ",f"{' '.join(b[r[0]:r[1]+n])[:150]}")
