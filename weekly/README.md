# weekly/

The weekly mix pipeline. The rules (deadline ladder, length window, RAM sizing, ranking, severity, stall limits, schedule) are constants
and code in `wk.py`; its docstring is the reference. The tests are in `test_wk.py`.

```
python3 weekly/wk.py ensure        # start the schedule+watchdog daemon (idempotent; run hourly and after a box replacement)
python3 weekly/wk.py status <N>    # stages, jobs, candidates, selection
python3 -m pytest -q weekly/test_wk.py
```

Optional curated crate: `deliver/<N>/crate.txt` + `titles.json`, placed before Friday 18:30 ET.
Files: `job.py` (one ladder job), `preflight.py`, `fulllen.py` (#69), `env.sh` / `run_env.sh` (live env, in-process only),
`render.sh` `tests.sh` `deliver.sh` `icloud.sh` `visuals.sh` `youtube.sh` `mac_free.sh`.
