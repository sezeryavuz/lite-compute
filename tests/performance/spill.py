"""Bounded sort and aggregation on a deterministic file larger than the buffer."""
import hashlib
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"contract"))
from client import Client, service
from formats import col

rows=1500000
width=20


def generate(path):
    h=hashlib.sha256()
    sums=[0]*100
    with path.open("wb") as f:
        def emit(b):
            h.update(b)
            f.write(b)
        emit((",".join("x%d"%i for i in range(width))+"\n").encode())
        for i in range(rows):
            key=i%100
            value=rows-i
            sums[key]+=value
            emit((f"{key:012},{value:012},"+",".join(f"{(value+37*j)%100000:012}" for j in range(width-2))+"\n").encode())
    assert 350*2**20<=path.stat().st_size<=480*2**20
    return h.hexdigest(),sums


def measure(root, stop, peak):
    while not stop.wait(.1):
        total=spill=0
        for f in (root/"scratch").rglob("*"):
            try:
                size=f.stat().st_size
                total+=size
                if "spill" in f.parts:spill+=size
            except FileNotFoundError:
                pass
        peak["scratch"]=max(total,peak["scratch"])
        peak["spill"]=max(spill,peak["spill"])


def run():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-spill-") as tmp:
        file=Path(tmp)/"stream.csv"
        root=Path(tmp)/"library"
        digest,sums=generate(file)
        print("D",digest,file.stat().st_size,flush=True)
        with service(root,profile="laptop") as (host,code,_):
            c=Client(host,code)
            dataset=c.dataset("Synthetic spill")
            stop=threading.Event()
            peak=dict(scratch=0,spill=0)
            t=threading.Thread(target=measure,args=(root,stop,peak),daemon=True)
            t.start()
            try:
                begin=time.monotonic()
                conn=http.client.HTTPConnection(host,timeout=150)
                with file.open("rb") as stream:
                    conn.request("POST","/api/v1/datasets/"+dataset+"/drafts",stream,
                        headers={**c.headers,"X-Content-SHA256":digest,"Content-Length":str(file.stat().st_size),
                                 "Idempotency-Key":uuid.uuid4().hex})
                    res=conn.getresponse()
                    draft=json.loads(res.read())
                    assert res.status==201,res.status
                conn.close()
                print("hash",time.monotonic()-begin,flush=True)
                begin=time.monotonic()
                schema=dict(format="csv",columns=[col("x%d"%i,"int64",unit="1") for i in range(width)])
                u,h=c.call("PUT","/drafts/"+draft["id"]+"/schema",schema)
                v=c.post("/datasets/"+dataset+"/versions",dict(draft=u["id"]),match=h["ETag"])
                assert v["table"]["rows"]==rows
                print("validate",time.monotonic()-begin,v["table"]["typed"],flush=True)
                for step in [dict(op="group",keys=["x0"],floatReview=True,aggregates=[dict(id="total",fn="sum",column="x1")]),
                             dict(op="sort",keys=["x1"])]:
                    begin=time.monotonic()
                    r=c.post("/versions/"+v["id"]+"/transforms/preview",dict(steps=[step]))
                    print(step["op"],time.monotonic()-begin,r["table"]["typed"],flush=True)
                    if step["op"]=="group":
                        assert r["table"]["rows"]==100
                        assert all(int(b)==sums[int(a)] for a,b in r["table"]["sample"])
                    else:
                        assert [int(r[1]) for r in r["table"]["sample"]]==list(range(1,13))
            finally:
                stop.set()
                t.join()
                print("peak",peak,"remaining",len(list((root/"scratch").iterdir())),flush=True)


if __name__=="__main__":
    run()
