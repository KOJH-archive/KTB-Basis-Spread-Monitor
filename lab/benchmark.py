"""Temporary synthetic recorder throughput check, unrelated to exchange latency."""
import tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from contextlib import closing
from time import perf_counter
import numpy as np
from lab.store import database
from lab.journal import HEADER,sync,summarize


def run():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"fixture.csv"
        stamp = datetime(2025,1,1,tzinfo=timezone.utc)
        path.write_text(HEADER+"\n",encoding="utf8")
        durations = []
        with closing(database(Path(d))) as db:
            for i in range(120):
                t = (stamp+timedelta(seconds=i)).isoformat()
                with path.open("a") as stream:
                    stream.write(f"1,{t},{t},{i},s,SYNTHETIC,C,A,B,VALID,,100"+","*12+"\n")
                before = perf_counter()
                count = sync(db,path)
                durations.append((perf_counter()-before)*1000)
                if count!=1:
                    raise ValueError("dropped cycle")
            report = summarize(db,"2025-01-01",stamp+timedelta(minutes=2))
            if report["complete"]!=2 or sync(db,path):
                raise ValueError("replay mismatch")
            print("SYNTHETIC cycles=120 bars=2 sync_ms p50 p95 max",np.percentile(durations,[50,95,100]))


if __name__=="__main__":
    run()
