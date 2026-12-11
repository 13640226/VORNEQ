"""Read-only workflow timing snapshot; final upload time is not yet observable here."""
import datetime,json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cache_admission as c
def dt(s):return datetime.datetime.fromisoformat(s.replace("Z","+00:00"))
def snapshot(run_id,attempt,expected_sha,now):
    run=c.api(f"/runs/{run_id}")
    c.need(run["id"]==run_id and run["run_attempt"]==attempt and run["head_sha"]==expected_sha
           and run["repository"]["id"]==c.REPO_ID,"timing run identity")
    page=c.api(f"/runs/{run_id}/attempts/{attempt}/jobs?per_page=100")
    jobs=page["jobs"]
    c.need(page["total_count"]==len(jobs) and len(jobs)<=100,"incomplete job timing page")
    selected=[{k:j.get(k) for k in ("id","name","status","conclusion","started_at","completed_at")} for j in jobs]
    c.need(len({j["id"] for j in selected})==len(selected),"duplicate job")
    created=dt(run["created_at"]);started=dt(run["run_started_at"])
    complete=run["status"]=="completed"
    done=[dt(j["completed_at"]) for j in selected if j["completed_at"]]
    if complete:
        c.need(done and all(j["status"]=="completed" and j["completed_at"] for j in selected),"incomplete completed run")
        end=max(done)
    else:end=now
    c.need(created<=started<=end,"invalid workflow timestamps")
    return dict(run_id=run_id,attempt=attempt,head_sha=expected_sha,status=run["status"],
        conclusion=run["conclusion"],created_at=run["created_at"],run_started_at=run["run_started_at"],
        last_job_completed_at=max(done).isoformat() if done else None,
        measured_until=end.isoformat(),complete=complete,queue_s=(started-created).total_seconds(),
        created_to_endpoint_s=(end-created).total_seconds(),run_start_to_endpoint_s=(end-started).total_seconds(),
        jobs=selected)
if __name__=="__main__":
    now=datetime.datetime.now(datetime.timezone.utc)
    current=snapshot(int(os.environ["GITHUB_RUN_ID"]),int(os.environ["GITHUB_RUN_ATTEMPT"]),os.environ["GITHUB_SHA"],now)
    historical=snapshot(48692556103,1,"1b0ce07d227d880ac3c76a59dde9f467aa47bd97",now)
    pilot=snapshot(c.ORIGIN_RUN,c.ORIGIN_ATTEMPT,c.ORIGIN_COMMIT,now)
    c.need(historical["complete"] and historical["conclusion"]=="success" and pilot["complete"] and pilot["conclusion"]=="success","historical timing status")
    print(json.dumps(dict(current=current,historical_full=historical,pilot=pilot,
        note="Current endpoint is a snapshot before final manifest/upload and job completion; final end-to-end ratio requires completed workflow metadata. Historical endpoints are last completed job, not update time.",
        live_release_hold="PRESERVED"),indent=2,sort_keys=True))
