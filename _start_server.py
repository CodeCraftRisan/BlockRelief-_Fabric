import subprocess
import sys
import os
import time

exe = os.path.abspath(os.path.join(".venv", "Scripts", "python.exe"))
script = os.path.abspath(os.path.join("backend", "fabric_api_v2.py"))
log = open(os.path.abspath("backend_server.log"), "a")
err = open(os.path.abspath("backend_server_err.log"), "a")
proc = subprocess.Popen(
    [exe, script],
    cwd=os.getcwd(),
    stdout=log,
    stderr=err,
)
with open(os.path.abspath("server_pid.txt"), "w") as f:
    f.write(str(proc.pid))
print("Started server PID:", proc.pid)