"""Synthetic CPU calibration; not a product benchmark or a speed qualification."""
import hashlib,json,time
def workload():
    payload=bytes(range(256))*65536
    h=hashlib.sha256()
    for _ in range(8):h.update(payload)
    acc=0
    for i in range(500000):acc=(acc*1664525+i+1013904223)&0xffffffff
    return h.hexdigest(),acc
def main():
    rows=[]
    for i in range(3):
        start=time.perf_counter();cpu=time.process_time()
        digest,checksum=workload()
        rows.append(dict(index=i+1,digest=digest,checksum=checksum,
                         wall_s=time.perf_counter()-start,cpu_s=time.process_time()-cpu))
    print(json.dumps(dict(profile="low",rounds=rows,algorithm="sha256-128MiB-and-500000-u32-iterations"),sort_keys=True))
if __name__=="__main__":main()
