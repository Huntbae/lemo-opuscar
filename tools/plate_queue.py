"""Blender 배경판 렌더 대기열. Blender 안에서(또는 `blender --background --python`) 한 번 실행해 두면,
`out/bp/queue/` 에 놓인 `*.job.json` 을 차례로 렌더한다. 작업 셸이 Blender를 직접 띄울 수 없을 때 쓴다.

    blender --background --python tools/plate_queue.py -- --hours 6

작업 파일:  {"frames_dir": "<킷>/out/plates/main", "env": {"CV_PROMO_SPEC": "...", "CV_DURATION": 165.6, "CV_PLATE_STILLS": "3,65"}}
  - frames_dir 는 킷의 out 폴더 아래여야 한다. env 는 CV_ 로 시작하는 값만 넘긴다.
  - 끝난 작업은 *.done.json 으로 이름이 바뀌고, 진행은 out/bp/state.txt, 렌더 기록은 out/bp/log_<작업 이름>.txt 에 남는다.
  - out/bp/stop 파일을 만들면 대기를 끝낸다. 정해 둔 시간이 지나도 스스로 끝난다.
"""
import glob
import json
import os
import subprocess
import sys
import time

import bpy

K = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = os.path.join(K, "out", "bp")
Q = os.path.join(J, "queue")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HOURS = float(argv[argv.index("--hours") + 1]) if "--hours" in argv else 6.0
os.makedirs(Q, exist_ok=True)


def state(msg):
    with open(os.path.join(J, "state.txt"), "a", encoding="utf8") as fh:
        fh.write(time.strftime("%m-%d %H:%M:%S ") + msg + "\n")


def run(job_path):
    name = os.path.basename(job_path)[: -len(".job.json")]
    try:
        with open(job_path, encoding="utf8") as fh:
            job = json.load(fh)
        frames_dir = os.path.abspath(job["frames_dir"])
        if not frames_dir.startswith(os.path.join(K, "out") + os.sep):
            raise ValueError("frames_dir 는 킷의 out 폴더 아래여야 합니다")
        env = dict(os.environ)
        env.update({k: str(v) for k, v in job.get("env", {}).items() if k.startswith("CV_")})
        os.makedirs(frames_dir, exist_ok=True)
        state("job_start " + name)
        with open(os.path.join(J, f"log_{name}.txt"), "w", encoding="utf8") as log:
            rc = subprocess.call([bpy.app.binary_path, "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                                  os.path.join(K, "engines", "blender", "scenes", "promo_line.py"), "--", "--frames-dir", frames_dir],
                                 cwd=os.path.join(K, "engines", "blender"), env=env, stdout=log, stderr=subprocess.STDOUT)
        state(f"job_done {name} rc={rc}")
    except Exception as e:  # noqa: BLE001
        state(f"job_error {name} {e!r}")
    os.replace(job_path, job_path[: -len(".job.json")] + ".done.json")


state(f"watch_start pid={os.getpid()} hours={HOURS}")
t_end = time.time() + HOURS * 3600
while time.time() < t_end:
    if os.path.exists(os.path.join(J, "stop")):
        os.remove(os.path.join(J, "stop"))
        break
    for jp in sorted(glob.glob(os.path.join(Q, "*.job.json"))):
        run(jp)
    time.sleep(3)
state("watch_end")
