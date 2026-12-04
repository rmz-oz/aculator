#!/bin/sh
# Repeated runs for #50: one endpoint at a time, three runs, a 10 s warm-up
# that is not recorded, the two modes taking turns on one server port.
# Needs the dataset and LOCUST_USERNAME/LOCUST_PASSWORD from the report.
#   sh docs/locust_results/repeated/run.sh
set -eu
OUT=${OUT:-docs/locust_results/repeated/runs}
PORT=${PORT:-8075}
mkdir -p "$OUT"
for rep in 1 2 3; do
  for mode in 0 1; do
    name=$([ $mode = 0 ] && echo precomputed || echo ondemand)
    BENCHMARK_ON_DEMAND=$mode python benchmark_server.py runserver 127.0.0.1:$PORT --noreload > /dev/null 2>&1 &
    pid=$!
    until curl -s -o /dev/null http://127.0.0.1:$PORT/accounts/login/; do sleep 1; done
    for ep in profile report; do
      for u in 1 10 50; do
        r=$([ $u = 1 ] && echo 1 || ([ $u = 10 ] && echo 2 || echo 10))
        locust -f locustfile.py --headless --host http://127.0.0.1:$PORT --tags $ep -u $u -r $r -t 10s --only-summary > /dev/null 2>&1
        locust -f locustfile.py --headless --host http://127.0.0.1:$PORT --tags $ep -u $u -r $r -t 40s --only-summary --csv "$OUT/${name}_${ep}_${u}u_r$rep" > /dev/null 2>&1
      done
    done
    kill $pid; wait $pid 2>/dev/null || true
  done
done
