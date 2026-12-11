"""Deterministic, exhaustive sample IDs; fixed pilot and future full schedule."""
TREES=("fix05e","fix05e-r1")
TEMPS=("cold","warm")
OPS=("read","export","download","chain")
SHARDS=8
def groups(plan):
    if plan=="pilot":return tuple(range(1,9))
    if plan=="full":return tuple(range(1,61))
    raise ValueError("unknown plan")
def partition(plan,shard):
    if type(shard) is not int or not 1<=shard<=SHARDS:raise ValueError("invalid shard")
    return tuple(i for i in groups(plan) if (i-1)%SHARDS==shard-1)
def samples(ids):
    return {(i,t,temp,op) for i in ids for t in TREES for temp in TEMPS for op in OPS}
if __name__=="__main__":
    import sys
    p,mode,s=sys.argv[1:]
    ids=groups(p) if mode=="serial" else partition(p,int(s)) if mode=="parallel" else (1,) if mode=="high" else ()
    if not ids:raise SystemExit("invalid mode")
    print(" ".join(map(str,ids)))
