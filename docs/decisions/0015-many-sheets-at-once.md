# 15. Many sheets at once, the total as a checksum, and the projector

Builds on [decision 14](0014-reading-cover-sheets-with-a-phone.md).

**Many sheets in one frame.** jsQR finds one code per image, so a pile had to be shown sheet by sheet. The phone now
uses zxing-cpp (Apache 2.0) compiled to WebAssembly by zxing-wasm (MIT), vendored in `grading/static/vendor/`. It
returns every code in the frame with its corners, and codes are paired into strips by student number. One photo of
papers fanned out so that each strip shows reads all of them; a strip with one code covered is counted and reported,
never guessed. In live video a sheet is taken when two frames in a row read the same points. If the WebAssembly file
does not load, jsQR still reads one sheet at a time.

**The written total is a checksum.** The digit model gives each box a probability per digit. `scan_decode.js` combines
them with the total the grader wrote: a reading that adds up to the total is far more likely than one that does not.
A 3% chance that the grader added wrong is part of the model, so clear digits are not bent to fit a wrong total; the
board says that the total differs. A cell under 0.9 is marked for a look, as before.

Measured on synthetic photos of 15 fanned papers (MNIST test digits, perspective, uneven light, blur, noise). The
softening of the model's probabilities was chosen on 6 photos; these are 6 other photos, 86 readable strips of 90:

| | box by box | with the total |
|---|---|---|
| Questions right | 500 of 516 | 512 of 516 |
| Sheets fully right | 70 of 86 | 83 of 86 |

All 4 wrong questions were marked; 37 of 516 cells (7%) were marked in all. The 4 strips not read had a code covered by
the next paper. On the 13 sheets of all 12 photos whose written total was wrong on purpose, 10 were read as written and 3
had one question changed to fit, each marked. A total read with doubt is marked too, since it may hide a wrong addition. Real handwriting on real paper is not measured yet.

**The projector.** `/scan/<token>/stage/` shows the reading to a room: handwriting beside the number, one dot per
student, the class mean of each question, and the program outcomes this assessment feeds as they would be if the sums
were saved. Nothing is saved by looking. Names are hidden until the instructor shows them.

**What the exam says.** The board shows each question's class mean and, from 20 sheets on, its correlation with the
sum of the other questions. Near 0 the question does not tell strong students from weak ones.

**Plausible but wrong.** The import preview now looks at lists that pass every check (`grading/grade_checks.py`): graded
out of another maximum, the same list as another assessment, a score column sorted on its own, and scores far from the
student's other work in the course. It asks; it never blocks. On the demo data it names 48 of 8640 grades, among them
all 28 finals typed as 0.
