"""Operator-only freshness policy; no visitor-facing messages."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {"루리웹","디시인사이드","더쿠","뽐뿌","클리앙","인벤"}

def assess(data, now, mode):
    try:
        at = datetime.fromisoformat(data["collected_at"])
        if at.tzinfo is None:
            raise ValueError("Missing timezone")
        age = (now - at).total_seconds() / 60
        if age < -2:
            raise ValueError("Future collection timestamp")
        age = max(0, age)
    except (TypeError, KeyError, ValueError):
        return True, None, "invalid collection timestamp"
    sources = data.get("sources")
    healthy = (isinstance(sources, list) and len(sources) == len(EXPECTED)
               and {s.get("source") for s in sources if isinstance(s,dict)} == EXPECTED
               and all(isinstance(s,dict) and s.get("ok") is True
                       and s.get("cached") is False
                       and isinstance(s.get("count"),int) and s["count"] > 0
                       for s in sources))
    ranking = data.get("rankings", {})
    healthy = healthy and isinstance(ranking,dict) and bool(ranking.get("realtime"))
    # Manual and push runs always test the full pipeline.
    if mode == "force":
        return True, age, "manual or code change"
    if not healthy:
        return age >= 12, age, "partial collection; 12-minute retry cooldown"
    threshold = 12 if mode == "primary" else 20
    return age >= threshold, age, f"healthy; threshold {threshold} minutes"

class PolicyTests(unittest.TestCase):
    def test_boundaries(self):
        now = datetime(2026,1,1,tzinfo=timezone.utc)
        def sample(minutes):
            return {"collected_at":(now-timedelta(minutes=minutes)).isoformat(),
                    "sources":[{"source":s,"ok":True,"cached":False,"count":20} for s in EXPECTED],
                    "rankings":{"realtime":[{}]}}
        for mode,minutes,wanted in [("primary",11,False),("primary",12,True),
                                     ("watchdog",19,False),("watchdog",20,True),
                                     ("force",0,True)]:
            with self.subTest(mode=mode,minutes=minutes):
                self.assertEqual(assess(sample(minutes),now,mode)[0],wanted)
        for bad in ("cached","zero","missing","failed","empty"):
            for minutes in (5,12):
                data=sample(minutes)
                if bad=="cached": data["sources"][0]["cached"]=True
                if bad=="zero": data["sources"][0]["count"]=0
                if bad=="missing": data["sources"].pop()
                if bad=="failed": data["sources"][0]["ok"]=False
                if bad=="empty": data["rankings"]["realtime"]=[]
                self.assertEqual(assess(data,now,"watchdog")[0],minutes>=12)
        self.assertTrue(assess({},now,"watchdog")[0])
        self.assertTrue(assess(sample(-10),now,"watchdog")[0])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=["primary","watchdog","force"],default="watchdog")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(PolicyTests)
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
        return
    try:
        data=json.loads((ROOT/"data"/"latest.json").read_text(encoding="utf-8"))
        if not isinstance(data,dict): data={}
    except (OSError,ValueError):
        data={}
    run,age,reason=assess(data,datetime.now(timezone.utc),args.mode)
    print(f"Collection needed: {run}; age minutes: {age}; reason: {reason}")
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as out:
            out.write(f"stale={str(run).lower()}\n")

if __name__=="__main__":
    main()
