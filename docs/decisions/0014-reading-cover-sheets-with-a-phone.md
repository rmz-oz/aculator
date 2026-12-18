# 14. Reading cover sheets with a phone

Instructors grade on paper and then type the points. aculator now prints a cover sheet for each student of an
assessment: a strip with a QR code at each end, two boxes per question and three for the total. The grader writes the
points in the boxes. On the computer the instructor starts a session from the import page, scans its QR code with a
phone, and shows the sheets to the phone's camera one by one.

How a sheet is read, all in the phone's browser (no app, nothing to install):

- jsQR (Apache 2.0, vendored in `grading/static/vendor`) looks for a code in each half of the frame. Both codes carry
  `ACU1:assessment:questions:L|R:student`, so a sheet of another assessment or another layout is refused by name.
- The six finder squares of the two codes give a least squares homography from millimetres on the strip to pixels.
  Each box is sampled through it, so a tilted or curved page still lands on the boxes.
- Box borders and specks are removed by connected pieces of ink. A small CNN (two convolutions, 99.1% on the MNIST
  test set, 278 KB of weights in `digits.json`, trained in a separate repository) reads each digit in plain JS.
- The phone sends the numbers, a confidence per question and a small PNG of each group of boxes. The photo itself
  never leaves the phone.

The computer polls the session and shows a table. A cell is marked when the model was unsure, the box was empty or the
points are over the maximum, and the sum is checked against the written total. The instructor types over a cell to
correct it. The table downloads as a CSV for Excel (semicolons, byte order mark), or the sums go to the normal import
preview as a file, so saving goes through decision 8 and nothing is written without the preview.

The phone link needs no sign in: the token is the key, it ends a day after the session starts, and it can only add
sheets for students enrolled in that offering. The board, sheets, table and export need the instructor.

Measured on 30 synthetic photos (MNIST test digits drawn into the boxes, rotation up to 12 degrees, perspective, uneven
light, blur, noise): 168 of 180 questions right, 22 of 30 sheets fully right, and every wrong cell was marked.

Later additions:

- Labels: the sheets page with `?strips=1` prints six strips to an A4 page, to cut and stick on each exam's first
  page instead of a separate cover sheet.
- A sheet already in the table is kept: a second read does not overwrite the instructor's corrections. *Read again*
  on the board removes the row, and the next read takes its place. The board shows how many students are read and
  who is missing.
- Fine tuning: `python manage.py scan_training_data scans.jsonl` writes the boxes with the points the instructor
  kept; `train_from_scans.py` in aculator_model passes them through the same `Digits.prepare` the phone uses, holds
  out a fifth of the students, and replaces `digits.json` only if the held out boxes are read better.
- Demo flow: [demo-scan.md](../demo-scan.md).
