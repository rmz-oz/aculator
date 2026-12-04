# Local Moodle gradebook verification

Verified #83 using a fake course in Moodle 4.5 running locally with moodle-docker.

The REST function `gradereport_user_get_grade_items` returned JSON for course ID 2. The response included `Quiz 1` for `Demo Student`, with `graderaw: 85`, `grademax: 100`, and `warnings: []`.

Only synthetic data was used.
