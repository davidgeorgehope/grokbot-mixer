# weekly/: the weekly mix pipeline (rule-based, resumable, mix-agnostic)

Replaces the per-mix one-off scripts (`mix13/`, `jobs/mix13_chain.sh`). the listener's rules (2026-12-04/05) live in code, not in agent judgment:

- **Deliver something by the deadline** (Saturday 06:00 ET). Target 60 min, accept anything in [55, 65]. Adding tracks is fine.
- **Spend compute.** Search and repair variants run in parallel. Before every launch the driver checks `MemAvailable - 3000 MB >= 2500 MB`, at most one launch per 60 s, and caps parallel jobs at the CPU count.
- **Start Friday ~20:30 ET** as a `jobs/runjob.sh` chain (setsid nohup), so the webhook wakes the bot when the driver exits. A coded watchdog relaunches a dead or hung driver.

## Run it

```
python3 weekly/wk.py ensure            # start the schedule+watchdog daemon (idempotent; call it hourly from the bot's routine and after a box replacement)
python3 weekly/wk.py status 14         # stages, ladder jobs, candidates, best plan
```

The daemon (`wk.py daemon`, a 2-minute loop) does the following on its own:

- **Friday 18:30.** Creates `deliver/<N>/run.json` (N = last mix + 1, start Friday 20:30, deadline Saturday 06:00). It then runs the preflight early (`drive --until table`): crate, fetch, preflight, table.
- **From 20:30.** The watchdog starts the full driver. On every pass it relaunches the driver if it is dead, or kills and relaunches it if its heartbeat is over 10 min old. If audio is not on Drive at the deadline, it posts a `weekly<N>-late` webhook.

Manual or one-off runs:

```
python3 weekly/wk.py init 14 --deadline 2026-12-12T06:00 --start 2026-12-11T20:30 [--crate my_crate.txt --titles titles.json]
python3 weekly/wk.py launch 14
```

A **curated crate**, if the bot or the listener picks one before Friday, goes in `deliver/<N>/crate.txt` with its `titles.json`. Without one, the `crate` stage builds an AUTO crate: 60 tracks from every earlier crate (taste-vetted) that are still analysed, playable and keyed, least-used in the last 5 shipped mixes first. The stage log says which kind of crate was used.

## Stages (`deliver/<N>/STATUS.json`, log `deliver/<N>/ladder.log`)

| Stage | What it does |
|---|---|
| crate | Uses the curated crate, or builds the AUTO crate. |
| fetch | Runs `restore_audio.py` for the crate tracks. |
| preflight | `preflight.py`: env check, Mac reachability and data-volume free space (runs the box's private net-repair script first, for a replaced box), track and key coverage, full length (#69, refetch with more than 8 h to go), bob16 coverage, crate size. A crate under 30 tracks is grown automatically, once. |
| table | Builds the pair table once (keyed), plus the planner vetoes and inherited window bans (`window_ban_base.json`). |
| ladder | The deadline ladder (below). |
| render | `render.sh`: mix_simple, master at TP -1.2, refuses pack_v5. |
| tests | `tests.sh`: guardrails plus full pytest, written to `qa_result.json` (known non-mix failures are listed in `known_nonmix.txt` and reported). |
| deliver_audio | Drive "DJ Mixes Archive", 128k plus tracklist; the previous mix's MP3 goes to Drive trash. |
| report | `REPORT.md`. A best-effort mix gets a GitHub issue listing every failing blend, plus a `weekly<N>-audio` webhook with the Drive link. |
| icloud | 320k master to iCloud "DJ Mixes". An unreachable Mac is retried (exit 3), never read as "0 MB free". |
| backup | Runs `backup_mixer_to_git.sh`. |
| visuals | Twin-turntable video on the Mac (Runpod only when the Mac data volume has less than 15 GB free). |
| youtube | Public upload. |

## Deadline ladder (D = deadline)

| Phase | When | Jobs (rule-based launch order) |
|---|---|---|
| A | start to D-3h | `quick` search (verify 4, so a plan exists early), then **repairs** of the best gated plans (1 to 6 failing blends, at least 54 min, up to 3 deep, `MIN_LEN=55`), then the `GRID` search variants. Each round carries every pair a real gate failed as `--ban`. |
| B | D-3h to D-1.5h | **Widen**: the crate plus up to 20 vetted library tracks, and a new wide pair table. Repairs use the wide crate (track swaps and inserts). Searches use the wide table once it is built. |
| C | D-1.5h onward | Stop the ladder. **Render the best plan**: inside [55, 65] first, then gate-pass, then fewest failing blends, then mildest (`SEV`), then closest to 60. No plan at all means EMERGENCY: the newest dry-verified search output (or a table-feasible pool plan) ships UNGATED, and loudly. |

- Every job is `job.py <kind>` under `run_env.sh`, writes `deliver/<N>/jobs/<tag>.result.json`, and is gated by the real-audio clip gate.
- The first gate-passing plan inside [55, 65] is selected immediately in any phase.
- If release tests fail before phase C, the plan is rejected and the ladder resumes. In phase C the mix ships anyway, with the failures in REPORT.md and an issue.
- In phase C, tests get at most `deadline - 15 min`.
- Jobs whose log stops growing for 25 min, or that run past their cap, are killed and relaunched once.

## Hard rules enforced in code
- `env.sh` is only loaded through `run_env.sh` (in the exec'd process). `job.py`, `render.sh`, `tests.sh` and `preflight.py` refuse to run without `WK_ENV=live-v1`, `FADE=tail`, `GATE_ALIGN_GUARD_MS=0`, `MASTER_TP_TARGET=-1.2` and pack_v4. They also refuse if `LATE_IN_BASS` or `TAIL_SHY_LEGACY` is set.
- Never pack_v5 (render refuses it) and never late_in_bass. The #66 tail fix is the default (rollback flag `TAIL_SHY_LEGACY=1` is refused by the weekly env).
- Parallel safety:
  - blend_gate clip files are per process, and infrastructure errors are retried once, then reported as `infra_error` fails and never cached (#70).
  - plan_search dry files are prefixed with `PS_TAG`.
  - Each job gets its own seesaw ban file, merged by the driver.

## Tests
`python3 -m pytest -q weekly/test_wk.py`

Covers ranking and selection, severity, phase boundaries, Mac-unreachable semantics, env-in-process, and #70 infra detection.
