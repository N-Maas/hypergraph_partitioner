#!/usr/bin/python3
import subprocess
import ntpath
import argparse
import os
import os.path
import sys
import shlex
from threading import Timer
import signal

###################################
# SETUP ENV
###################################
algorithm = "KaFFPa-PerfectlyBalanced"
kaffpa = os.environ.get("KAFFPA")
assert (kaffpa != None), "check env.sh"
###################################

# KaFFPa uses its specialized perfectly balanced configuration
# (see app/balance_configuration.h in KaHIP) if and only if imbalance == 0
EPSILON = 0.0

# defaults that are used unless they are overridden via --args
default_args = {
  "--preconfiguration": "ssocial",
}

parser = argparse.ArgumentParser()
parser.add_argument("graph", type=str)
parser.add_argument("k", type=int)
parser.add_argument("epsilon", type=float)  # kept for interface compatibility; ignored (always 0)
parser.add_argument("seed", type=int)
parser.add_argument("objective", type=str)
parser.add_argument("timelimit", type=int)
parser.add_argument("--config", type=str, default = "")
parser.add_argument("--name", type=str, default = "")
parser.add_argument("--args", type=str, default = "")

args = parser.parse_args()

if args.name != "":
  algorithm = args.name

if args.epsilon != EPSILON:
  print(f"Warning: epsilon={args.epsilon} is ignored, perfectly balanced partitioning always uses epsilon=0", file=sys.stderr)

args_list = shlex.split(args.args)
for arg in args_list:
  assert not arg.startswith("--imbalance"), "imbalance must not be set, it is always zero"
  assert not arg.startswith("--output_filename"), "output_filename is set by the script"
for arg_key in default_args:
  assert arg_key.startswith("--") and not ("=" in arg_key), f"Invalid default argument: {arg_key}"
  if not any(a for a in args_list if a.startswith(arg_key)):
    args_list.append(f"{arg_key}={default_args[arg_key]}")

# Run KaFFPa
output_part_file = args.graph + ".part." + str(args.k) + "." + str(args.seed) + ".perfectly_balanced"
kaffpa_proc = subprocess.Popen([kaffpa,
                                args.graph,
                                "--k=" + str(args.k),
                                "--seed=" + str(args.seed),
                                "--imbalance=0",
                                "--output_filename=" + output_part_file,
                                *args_list],
                                stdout=subprocess.PIPE, universal_newlines=True, preexec_fn=os.setsid)

def kill_proc(*_):
  os.killpg(os.getpgid(kaffpa_proc.pid), signal.SIGTERM)

signal.signal(signal.SIGINT, kill_proc)
signal.signal(signal.SIGTERM, kill_proc)

t = Timer(args.timelimit, kill_proc)
t.start()
out, err = kaffpa_proc.communicate()
t.cancel()

total_time = 2147483647
cut = 2147483647
km1 = 2147483647
imbalance = 1.0
timeout = "no"
failed = "no"

if kaffpa_proc.returncode == 0:
  # Extract metrics out of KaFFPa output
  for line in out.split('\n'):
    s = str(line).strip()
    if s.startswith("cut"):
      cut = int(s.split('cut')[1])
      km1 = cut
    if s.startswith("balance"):
      imbalance = float(s.split('balance')[1]) - 1.0
    if "time spent for partitioning" in s:
      total_time = float(s.split('time spent for partitioning')[1])
elif kaffpa_proc.returncode == -signal.SIGTERM:
  timeout = "yes"
else:
  failed = "yes"

if os.path.exists(output_part_file):
  os.remove(output_part_file)

# CSV format: algorithm,graph,timeout,seed,k,epsilon,num_threads,imbalance,totalPartitionTime,objective,km1,cut,failed
print(algorithm,
      ntpath.basename(args.graph),
      timeout,
      args.seed,
      args.k,
      EPSILON,
      1,
      imbalance,
      total_time,
      args.objective,
      km1,
      cut,
      failed,
      sep=",")
