"""Position study: re-solve the street-study boards with swapped ranges and with identical ranges.

Runs run_streets.py then analyze.py once per variant, writing results_<variant>.json and summary_<variant>.json.
Usage: python run_position.py <poker-solver dir>
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for variant in ("same", "swapped"):
    env = dict(os.environ, RANGES=variant, STREET_OUT=f"results_{variant}.json",
               STREET_SUMMARY=f"summary_{variant}.json")
    subprocess.run([sys.executable, os.path.join(HERE, "run_streets.py"), sys.argv[1]], env=env, check=True)
    subprocess.run([sys.executable, os.path.join(HERE, "analyze.py")], env=env, check=True,
                   stdout=subprocess.DEVNULL)
    print("variant done", variant, flush=True)
print("all done", flush=True)
