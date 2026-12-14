"""Public schema and checks for a local read-only probe. No graphics are inputs."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

# Sequential writes by probe/Export.cs, without compiler-dependent alignment.
DTYPE = np.dtype([
    ("t","<u2"), ("vehicle","<u2"), ("identity","<u4"), ("segment","<u2"),
    ("slot","u1"), ("offset","u1"), ("v100","<u2"), ("path","<u4"),
    ("pos","u1"), ("next_slot","u1"), ("next_seg","<u2"), ("next_unit","<u4"),
    ("x10","<i4"), ("z10","<i4"), ("blocked","u1"), ("waiting","u1")
])
assert DTYPE.itemsize == 36
TABLES = ("nodes", "segments", "lanes", "turns")
TICKS = 8


def check(ok, why):
    if not ok:
        raise ValueError(why)


def rows(path: Path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)


def write_csv(path: Path, fields, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(fields.split() if isinstance(fields,str) else fields)
        writer.writerows(data)


def to_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n",
                    encoding="utf-8",newline="\n")


def digest(path: Path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        while chunk:=f.read(1048576):
            h.update(chunk)
    return h.hexdigest()


def read_vehicles(directory: Path):
    path=directory/"cars.bin"
    if path.exists():
        check(path.stat().st_size%DTYPE.itemsize==0,"Unfinished vehicle record")
        return np.fromfile(path,dtype=DTYPE)
    with np.load(directory/"cars.npz",allow_pickle=False) as columns:
        check(set(columns.files)==set(DTYPE.names),"Missing columns")
        data=np.empty(len(columns["t"]),dtype=DTYPE)
        for key in DTYPE.names:
            v=columns[key]
            check(v.dtype==data[key].dtype and v.shape==data.shape,"Bad column "+key)
            data[key]=v
        return data


def validate(directory: Path, cars):
    census=list(rows(directory/"census.csv"))
    t=[int(r["tick"]) for r in census]
    check(len(t)>1 and t==list(range(0,t[-1]+1,TICKS)),"Census frame gap")
    check(len(set(int(r["game_frame"])-int(r["tick"]) for r in census))==1,"Game frame skipped")
    check(int(cars["t"].max())<=t[-1] and not np.any(cars["t"]%TICKS),"Vehicle ticks")
    key=cars["t"].astype(np.int64)*65536+cars["vehicle"]
    check(np.all(key[1:]>key[:-1]),"Vehicle identity or tick collision")
    for k,mask in (("vehicles",np.ones(len(cars),bool)),("tracked",cars["segment"]!=0),("stationary",cars["v100"]<10)):
        got=np.bincount(cars["t"][mask]//TICKS,minlength=len(census))
        check(np.array_equal(got,[int(r[k]) for r in census]),"Census mismatch "+k)
    n=int(census[-1]["seen"])
    a=np.full(n+1,-1,dtype=int)
    z=np.full(n+1,t[-1]+1,dtype=int)
    vid=np.zeros(n+1,dtype=int)
    for r in rows(directory/"life.csv"):
        i,slot,tick=int(r["identity"]),int(r["id"]),int(r["tick"])
        check(0<i<=n and 0<slot<65536 and 0<=tick<=t[-1],"Lifecycle range")
        if r["kind"]=="enter":
            check(a[i]==-1,"Duplicate generation")
            a[i],vid[i]=tick,slot
        else:
            check(r["kind"]=="exit" and vid[i]==slot and a[i]<tick and z[i]>t[-1],"Unmatched exit")
            z[i]=tick
    ids=cars["identity"]
    check(np.all(a[1:]>=0) and np.all(vid[ids]==cars["vehicle"]),"Missing assigned car")
    check(np.all((a[ids]<=cars["t"])&(cars["t"]<z[ids])),"Sample outside observed lifetime")
    expected=((z[1:]+7)//8-(a[1:]+7)//8)
    check(np.array_equal(np.bincount(ids,minlength=n+1)[1:],expected),"Missing active snapshot")
    terminal={}
    counts={}
    for row in rows(directory/"terminals.csv"):
        i=int(row["identity"])
        check(0<i<=n and i not in terminal,"Duplicate vehicle endpoint")
        status=row["status"]
        check(status in {"present","released","untracked","replaced"},"Unknown endpoint class")
        check(int(row["last_tick"])==z[i]-1 and (status=="present")==bool(z[i]>t[-1]),"Endpoint timing")
        terminal[i]=status
        counts[status]=counts.get(status,0)+1
    check(len(terminal)==n,"Incomplete endpoints")
    return {"terminal_states":counts,"samples":len(census),"end":t[-1],"observations":len(cars),"generations":n,
            "population_start":int(census[0]["population"]),"population_end":int(census[-1]["population"]),
            "unmatched_path_records":int((cars["segment"]==0).sum()),"preexisting":int((a==0).sum()),
            "still_present":int((z[1:]>t[-1]).sum()),"subsample":int((expected==0).sum())}
