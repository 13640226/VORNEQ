"""Deterministic capacity admission. Full qualification never changes its low profile."""
import json,sys
# app_mib, app_cpu, PG_mib, PG_cpu, minimum host free MiB, minimum host cores
LIMITS={"low":(512,0.5,512,1,1800,2),"medium":(1024,1,1024,1,3072,2),"high":(2048,2,2048,2,5120,4)}
def choose(mode,cores,free_mib):
    if mode not in ("parallel","regression","fast","high") or type(cores) is not int or type(free_mib) is not int:
        raise ValueError("invalid capacity inputs")
    allowed=("high","medium") if mode in ("fast","high") else ("low",)
    for profile in allowed:
        am,ac,pm,pc,minfree,mincpu=LIMITS[profile]
        if free_mib>=minfree and cores>=mincpu:
            return dict(mode=mode,host_cores=cores,host_free_mib=free_mib,profile=profile,
                        app_mib=am,app_cpu=ac,pg_mib=pm,pg_cpu=pc,min_free_mib=minfree,min_host_cores=mincpu)
    raise ValueError("HOLD_INSUFFICIENT_HOST_CAPACITY")
if __name__=="__main__":
    mode,cores,free=sys.argv[1:]
    print(json.dumps(choose(mode,int(cores),int(free)),sort_keys=True))
