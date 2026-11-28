"""A failing remote training job must make train_remote.sh exit nonzero (11-28: a LightGBM crash on the home Mac was reported as rc=0).
ssh/scp are faked on PATH: the remote .done file holds the job's exit code."""
import os, stat, subprocess, tempfile, textwrap
SCRIPT = '/workspace/mixes/protrans/replica/joint_work/train_remote.sh'

def _run(rc_remote):
    d = tempfile.mkdtemp()
    ssh = os.path.join(d, 'ssh')
    open(ssh, 'w').write(textwrap.dedent(f'''\
        #!/usr/bin/env bash
        cmd="${{@: -1}}"
        case "$cmd" in
          *memory_pressure*) echo "8000 10";;
          "test -f"*) exit 0;;
          *"cat "*".done"*) echo {rc_remote};;
          *"tail -5"*) echo "fake log tail";;
          *) exit 0;;
        esac
        '''))
    scp = os.path.join(d, 'scp'); open(scp, 'w').write('#!/usr/bin/env bash\nexit 0\n')
    for f in (ssh, scp): os.chmod(f, os.stat(f).st_mode | stat.S_IXUSR)
    env = dict(os.environ, PATH=d + ':' + os.environ['PATH'], TRAIN_HOST='fakehost')
    return subprocess.run(['bash', SCRIPT, 'train', '2'], env=env, capture_output=True, text=True, timeout=60)

def test_failing_remote_job_exits_nonzero_and_says_so():
    r = _run(1)
    assert r.returncode == 1, (r.returncode, r.stdout[-300:], r.stderr[-300:])
    assert 'REMOTE JOB FAILED' in r.stderr

def test_successful_remote_job_exits_zero():
    r = _run(0)
    assert r.returncode == 0, (r.stdout[-300:], r.stderr[-300:])

def test_missing_exit_code_is_a_failure():
    r = _run('')
    assert r.returncode != 0
