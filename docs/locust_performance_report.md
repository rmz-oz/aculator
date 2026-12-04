# Locust Performance Benchmark (#50)

## 1. Objective

The objective of this benchmark is to evaluate the performance
of the Student Profile and Course Report endpoints with and
without precomputed scores under different concurrent user loads.

## 2. Experimental Setup

### Environment

- Hardware: Apple MacBook Air M4
- Database: PostgreSQL 16 (Docker)
- Python: 3.12.8
- Django: 5.2.18
- Locust: 2.48.0
- Server: Local Django development server

### Dataset

A synthetic department covering 10 academic years was generated
using a fixed random seed of 42.

| Entity | Count |
|---|---:|
| Students | 400 |
| Academic years | 10 |
| Terms | 20 |
| Courses | 8 |
| Course offerings | 160 |
| Learning outcomes | 480 |
| Program outcomes | 11 |
| Enrollments | 2400 |
| Grades | 9600 |

## 3. Methodology

Two calculation modes were evaluated:

- **Precomputed:** Uses the existing precomputed score tables
  and materialized department-level results.
- **On-demand:** Calculates the corresponding results at
  request time instead of reading the precomputed results.

A benchmark-specific server was used to switch between
these modes without modifying the production views. Two
reads are swapped: the department PO means on the student
profile, and the LO and PO scores of the class report. The
student's own scores are read the same way in both modes.

Before load testing, the equivalence of the calculated
results was verified using a numerical tolerance of 1e-6.
`grading/test_benchmark.py` repeats this check in CI, so the
on-demand mode cannot drift from what the app computes.

### Load Testing Configuration

| Concurrent users | Spawn rate | Duration |
|---:|---:|---:|
| 1 | 1 user/s | 120 seconds |
| 10 | 2 users/s | 120 seconds |
| 50 | 10 users/s | 120 seconds |

Each simulated user authenticated before accessing the endpoints.

The same database, student IDs, course offering IDs,
and Locust workload configuration were used in both modes.

The wait time between requests was 1 to 3 seconds.

## 4. Results

All six benchmark runs completed successfully.

A total of 5,849 HTTP requests were recorded,
including authentication requests, with zero failures.

All response times below are expressed in milliseconds.

### Student Profile

| Users | Mode | Requests | Mean | P50 | P95 | P99 | Req/s |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Precomputed | 31 | 67.90 | 73 | 93 | 93 | 0.26 |
| 1 | On-demand | 29 | 268.35 | 270 | 290 | 290 | 0.24 |
| 10 | Precomputed | 299 | 58.19 | 57 | 78 | 87 | 2.50 |
| 10 | On-demand | 292 | 322.47 | 280 | 540 | 810 | 2.44 |
| 50 | Precomputed | 1489 | 43.92 | 43 | 65 | 80 | 12.44 |
| 50 | On-demand | 689 | 3393.84 | 3400 | 4900 | 5600 | 5.75 |

### Course Report

| Users | Mode | Requests | Mean | P50 | P95 | P99 | Req/s |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Precomputed | 34 | 42.33 | 41 | 51 | 74 | 0.29 |
| 1 | On-demand | 27 | 37.16 | 38 | 47 | 52 | 0.23 |
| 10 | Precomputed | 274 | 34.77 | 35 | 47 | 51 | 2.29 |
| 10 | On-demand | 251 | 45.36 | 37 | 110 | 160 | 2.10 |
| 50 | Precomputed | 1427 | 26.78 | 26 | 42 | 54 | 11.92 |
| 50 | On-demand | 763 | 773.60 | 740 | 1300 | 1700 | 6.37 |

### Average Response Time Speedup

Speedup is calculated as:

On-demand mean response time / Precomputed mean response time

| Users | Student Profile | Course Report |
|---:|---:|---:|
| 1 | 3.95x | 0.88x |
| 10 | 5.54x | 1.30x |
| 50 | 77.27x | 28.88x |

A speedup greater than 1 indicates that the precomputed
approach achieved a lower average response time.

## 5. Performance Graph

![Performance comparison](locust_results/performance_comparison.png)

The vertical axis uses a logarithmic scale to improve
the readability of response times across different magnitudes.

## 6. Analysis

### Student Profile

The precomputed approach achieved lower average response
times at all tested concurrency levels.

At 50 concurrent users, the average response time decreased
from 3393.84 ms to 43.92 ms, representing approximately
a 77.27x speedup and a 98.71% reduction in response time.

The P95 response time also decreased from 4900 ms to 65 ms.

These results demonstrate the benefit of avoiding repeated
department-wide score calculations during requests.

### Course Report

At one concurrent user, the on-demand approach was slightly
faster than the precomputed approach.

However, the precomputed approach performed better at
10 and 50 concurrent users.

At 50 concurrent users, the average response time decreased
from 773.60 ms to 26.78 ms, representing approximately
a 28.88x speedup and a 96.54% reduction in response time.

Because both endpoints were exercised in the same workload,
the Course Report results may also reflect resource contention
caused by Student Profile calculations.

### Throughput

At 50 concurrent users, the combined throughput of the
two measured endpoints was:

- Precomputed: 24.36 requests/second
- On-demand: 12.13 requests/second

The precomputed approach handled approximately twice as many
endpoint requests per second under the tested workload.

### What the numbers measure

The two swapped reads, timed alone on the same database
(median of five calls, ten class reports):

| Read | Precomputed | On-demand |
|---|---:|---:|
| Department PO means | 0.4 ms | 353 ms |
| Class report scores | 7.9 ms | 9.5 ms |

- Almost all of the difference comes from the department means.
  A class report costs nearly the same in both modes.
- All requests share one development server process. At 50 users
  the on-demand profile requests queue behind each other, and the
  class report requests wait in the same queue. The 28.88x for the
  Course Report at 50 users is mostly that wait, not the cost of
  the report.
- Each user waits 1 to 3 seconds between requests, so throughput
  is close to 50 / (2 s + mean response time): 24.6 predicted
  against 24.36 measured precomputed, 12.2 against 12.13 on demand.
  The precomputed server was limited by the wait time, not by its
  capacity, which this test did not reach.
- The clearest single figure is the cost of one profile with no
  load: 268 ms on demand against 68 ms precomputed.
- Each scenario ran once, so small differences, such as 0.88x for
  the Course Report at one user, are within run-to-run noise.

## 7. Limitations

- Each scenario was executed once.
- Tests were conducted on a local development environment.
- Django's development server was used rather than a
  production deployment.
- Database and operating system cache conditions were
  not explicitly controlled.
- Both endpoints were tested together, so resource contention
  may affect their individual performance.
- The dataset was synthetic.
- Percentile estimates from the single-user tests are based
  on relatively small sample sizes.
- The benchmark evaluates read performance, not the cost
  of refreshing precomputed scores after updates.

Therefore, these results should not be interpreted as
production capacity measurements.

## 8. Reproducibility

The benchmark implementation and raw results are available in:

- `locustfile.py`
- `benchmark_server.py`
- `docs/locust_results/`

### Install dependencies

    python -m pip install -r requirements-bench.txt

### Prepare the dataset

Configure `DATABASE_URL` to point to a fresh, dedicated PostgreSQL benchmark database.

    python manage.py migrate
    python manage.py fake_data --students 400 --years 10 --seed 42

Create an authorized test account with the head-of-department role. Set its credentials in the Locust terminal:

    export LOCUST_USERNAME="<test_username>"
    export LOCUST_PASSWORD="<test_password>"

The default student and course offering IDs in `locustfile.py` are the ones this command creates on a fresh database. On another database, set `LOCUST_STUDENT_IDS` and `LOCUST_OFFERING_IDS` (comma separated).

### Start the benchmark server

For precomputed mode:

    BENCHMARK_ON_DEMAND=0 python benchmark_server.py runserver 127.0.0.1:8000 --noreload

For on-demand mode, stop the previous server and run:

    BENCHMARK_ON_DEMAND=1 python benchmark_server.py runserver 127.0.0.1:8001 --noreload

The on-demand mode bypasses the selected precomputed score reads without physically removing the database tables or materialized views.

### Run the load tests

Run Locust in a separate terminal while the benchmark server is running.

Example for 50 concurrent users in precomputed mode:

    locust -f locustfile.py --headless --host http://127.0.0.1:8000 -u 50 -r 10 -t 120s --csv docs/locust_results/precomputed_50users

Repeat the benchmark for both calculation modes using the following configurations:

| Users | Spawn rate | Duration |
|---:|---:|---:|
| 1 | 1 | 120s |
| 10 | 2 | 120s |
| 50 | 10 | 120s |

Use port 8001 and the `ondemand` output prefix for on-demand tests. Use distinct CSV output names for each scenario.

The original precomputed and on-demand measurements were conducted on December 2 and December 3, 2026, respectively, using different local ports. This introduces possible environmental variation.

### Regenerate the performance graph

    python docs/locust_results/plot_results.py

The generated graph is saved as:

`docs/locust_results/performance_comparison.png`
## 9. Conclusion

The benchmark demonstrates that precomputed score storage
provides substantial read-performance improvements under
concurrent workloads in the tested environment.

The largest improvement is on the Student Profile: with the
department means precomputed it stays near 100 ms at 50
concurrent users, against about 15 s on demand (section 10).
Precomputing them saves about 350 ms of work on every profile;
without it one server process saturates under load. The Course
Report costs about the same both ways when measured on its own;
the 28.88x of section 4 came from sharing the server with the
profile requests.

The results support the use of precomputed score tables
and materialized department-level results for improving
the responsiveness of Aculator's reporting endpoints.

## 10. Repeated runs, one endpoint at a time (December 4)

The first runs mixed both endpoints and ran each scenario once. To
separate the two effects, every scenario was repeated three times
with one endpoint per run, a 10 second warm-up that is not recorded,
and 40 seconds measured. The two modes took turns on the same port.
Machine: Apple M2, 16 GB, so the times are not comparable with the
M4 numbers above; compare the two modes with each other.

Median of the three runs (all three runs in `locust_results/repeated/summary.csv`,
script in `locust_results/repeated/run.sh`):

| Endpoint | Users | Precomputed mean | On-demand mean | Precomputed req/s | On-demand req/s |
|---|---:|---:|---:|---:|---:|
| Student Profile | 1 | 87 ms | 487 ms | 0.49 | 0.37 |
| Student Profile | 10 | 70 ms | 1887 ms | 4.57 | 2.38 |
| Student Profile | 50 | 113 ms | 14870 ms | 22.07 | 0.89 |
| Course Report | 1 | 59 ms | 58 ms | 0.54 | 0.52 |
| Course Report | 10 | 60 ms | 56 ms | 4.76 | 4.82 |
| Course Report | 50 | 68 ms | 104 ms | 23.28 | 21.89 |

12,237 requests, no failures.

- Student Profile: precomputing the department means is what keeps it
  usable. On demand, 50 users bring one server process to 0.89
  requests per second with a 15 second mean; precomputed, the users'
  own wait time is the limit.
- Course Report: alone, the two modes are the same within the
  spread of the runs. Its 28.88x in section 4 came from sharing the
  server with on-demand profile requests.
- The spread between runs is large under load (precomputed profile
  at 50 users: 65, 567 and 113 ms), so single runs should not be
  compared closely.
