# 13. Grades from ALMS

ALMS is Moodle. Its web service `gradereport_user_get_grade_items` returns the gradebook of a course: one entry per
student, each with the grade items. The instructor matches each ALMS item to an assessment, previews, and confirms
(#17, #83, #84). The local check against Moodle 4.5 is in [moodle-gradebook-verification](../moodle-gradebook-verification.md).

What is read:

- Only activity and manual items (`itemtype` `mod` or `manual`) with a numeric range from 0. Course and category
  totals, scales and outcomes are left out: Aculator computes its own totals.
- `graderaw`, the grade the gradebook shows, overrides included. An empty grade is skipped and never clears a grade
  here.
- Students are matched by `useridnumber` against the student number, as in the CSV import. A number used by two ALMS
  users, a different course id, Moodle warnings, or grades that still need recalculation stop the import.
- An item and its assessment must have the same maximum score. Nothing is rescaled.

Saving is the CSV path (decision 8): the preview is signed and bound to the instructor and the offering, and the
confirm step writes every matched assessment in one SERIALIZABLE transaction, after checking that no grade, enrollment
or assessment changed since the preview. The grade history records the instructor.

The connection: `ALMS_BASE_URL`, `ALMS_TOKEN` and `ALMS_COURSE_MAP` (see `.env.example`). HTTPS only; plain HTTP to
localhost only with `DEBUG`. The token is sent in the POST body, never in the URL. Without these settings the button
is hidden and the page says it is not set up. The demo deployment has none, so `render.yaml` does not list them.

Not done: the university's URL, a service token, and which Moodle course belongs to which offering. A mapping page can
replace `ALMS_COURSE_MAP` when there are more courses than a setting can hold.
