from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Term(models.Model):
    """An academic term, e.g. 2026 Fall."""

    class Season(models.TextChoices):
        FALL = "fall", _("Fall")
        SPRING = "spring", _("Spring")
        SUMMER = "summer", _("Summer")

    year = models.PositiveSmallIntegerField()
    season = models.CharField(max_length=10, choices=Season.choices)

    class Meta:
        ordering = ("-year", "season")
        constraints = (
            models.UniqueConstraint(fields=["year", "season"], name="uniq_term"),
        )

    def __str__(self):
        return f"{self.year} {self.get_season_display()}"


class ProgramOutcome(models.Model):
    """A program-level outcome (PO) of the department, shared by all courses."""

    code = models.CharField(max_length=10, unique=True)  # e.g. "PO1"
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return self.code


class POComponent(models.Model):
    """A separately evidenced component of a program outcome (MÜDEK 3.3, #25)."""

    program_outcome = models.ForeignKey(
        ProgramOutcome,
        on_delete=models.CASCADE,
        related_name="components",
    )
    code = models.CharField(max_length=10)  # e.g. "a", unique within the PO
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("program_outcome__code", "code")
        constraints = (
            models.UniqueConstraint(fields=["program_outcome", "code"], name="uniq_po_component"),
        )

    def __str__(self):
        return f"{self.program_outcome.code}.{self.code}"


class Course(models.Model):
    """A course in the catalog. Term-independent; see CourseOffering."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=200)
    ects = models.PositiveSmallIntegerField()
    is_elective = models.BooleanField(default=False)
    # The class report's "share at or above" uses this; empty falls back to
    # the department-wide target (target.py, #20).
    threshold = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MaxValueValidator(100)],
        help_text="Overrides the default target for this course's class report. Leave blank to use the department default.",
    )

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} - {self.name}"


def refuse_moving_graded(instance, field, grades):
    """Grades stay in their term's partition (#33), and the database refuses
    moving what they hang on. Say so in the form instead of failing with a 500."""
    if instance.pk is None:
        return
    saved = type(instance).objects.filter(pk=instance.pk).values_list(field, flat=True).first()
    if saved is not None and saved != getattr(instance, field) and grades().exists():
        raise ValidationError({
            field.removesuffix("_id"): "This has grades and cannot move. Delete the grades first, or create a new one.",
        })


class CourseOffering(models.Model):
    """A course taught in a specific term (course + term).

    Learning outcomes, assessments and enrollments hang off the offering,
    not the course, so a course can change them between terms.
    PROTECT on both FKs: deleting a course or term must not silently wipe
    its grading data.
    """

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="offerings")
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name="offerings")
    ects = models.PositiveSmallIntegerField()

    # Who teaches this offering. Instructors see only the offerings listed here.
    instructors = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="teaching"
    )

    # What the instructor wrote over the catalogue's text: {"objective", "reading", "weeks"} (course_syllabus.py).
    syllabus_text = models.JSONField(default=dict, blank=True, editable=False)

    # What the instructor keeps beside the marks in the workbook, by student: {"attendance", "letter", "note",
    # "work": {assessment id: percent}} (workbook.py). It is not part of any score.
    beside = models.JSONField(default=dict, blank=True, editable=False)

    class Meta:
        ordering = ("-term__year", "term__season", "course__code")
        constraints = (
            models.UniqueConstraint(fields=["course", "term"], name="uniq_offering_course_term"),
        )

    def save(self, *args, **kwargs):
        # A new offering takes the catalog ECTS unless one is given. Later
        # catalog edits leave it alone, so past PO scores do not move (#80).
        if self._state.adding and self.ects is None:
            self.ects = self.course.ects
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        refuse_moving_graded(self, "term_id", lambda: Grade.objects.filter(enrollment__offering=self))

    def __str__(self):
        return f"{self.course.code} ({self.term})"


class LearningOutcome(models.Model):
    """A learning outcome (LO) of one offering.

    Belongs to the offering rather than the course, so the same course can
    have different LOs in different terms.
    """

    offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="learning_outcomes"
    )
    code = models.CharField(max_length=10)  # e.g. "LO1", unique within the offering
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("offering", "code")
        constraints = (
            models.UniqueConstraint(fields=["offering", "code"], name="uniq_lo_code_per_offering"),
        )

    def __str__(self):
        return f"{self.offering} / {self.code}"


class Assessment(models.Model):
    """A graded item of an offering (midterm, quiz, project, ...)."""

    offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="assessments"
    )
    name = models.CharField(max_length=100)  # e.g. "Midterm"
    # Upper bound for Grade.score, checked in Grade.clean(). Must be positive,
    # the calculation divides by it.
    max_score = models.DecimalField(
        max_digits=6, decimal_places=2, default=100,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Its share of the course grade, as the syllabus says. Outcome scores do not use it.",
    )
    held_on = models.DateField(null=True, blank=True, help_text="The day of the exam, or the day it was due.")
    # The exam's own parts: [{"name": "A", "topic": "", "max": 20, "los": {"LO1": 4}}], levels 0 to 5.
    questions = models.JSONField(default=list, blank=True)
    # A makeup (bütünleme) replaces the final for the students who take it
    # (#105, decision 0011): a graded score here leaves `replaces` out of
    # that student's calculation. Same offering, and no chains.
    replaces = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="replaced_by",
        help_text="For a makeup: the assessment it replaces for the students who take it.",
    )

    class Meta:
        ordering = ("offering", "name")
        constraints = (
            models.UniqueConstraint(
                fields=["offering", "name"],
                name="uniq_assessment_name_per_offering",
            ),
            models.CheckConstraint(
                condition=models.Q(max_score__gt=0),
                name="assessment_max_score_positive",
            ),
            models.CheckConstraint(
                condition=~models.Q(replaces=models.F("pk")),
                name="assessment_not_replacing_itself",
            ),
        )

    def __str__(self):
        return f"{self.offering} / {self.name}"

    def term_grades(self):
        """This assessment's grades, read from its term's partition only (#33)."""
        return self.grades.filter(term_id=self.offering.term_id)

    def clean(self):
        refuse_moving_graded(self, "offering_id", lambda: self.grades.all())
        # Moving a replaced assessment would leave its makeup in another offering.
        if self.pk and self.offering_id and Assessment.objects.filter(
            replaces_id=self.pk
        ).exclude(offering_id=self.offering_id).exists():
            raise ValidationError({"offering": "A makeup replaces this assessment; move or unlink the makeup first."})
        if self.replaces_id is not None:
            replaced = self.replaces
            if replaced.pk == self.pk:
                raise ValidationError({"replaces": "An assessment cannot replace itself."})
            if replaced.offering_id != self.offering_id:
                raise ValidationError({"replaces": "A makeup can only replace an assessment of the same course offering."})
            if replaced.replaces_id is not None or (self.pk and Assessment.objects.filter(replaces_id=self.pk).exists()):
                raise ValidationError({"replaces": "A makeup cannot replace another makeup, and a replaced assessment cannot replace one."})
        # Lowering the maximum under a score already given would put that
        # student above 100% in every LO and PO it feeds (#101).
        if self.pk is None or self.max_score is None:
            return
        highest = self.grades.aggregate(models.Max("score"))["score__max"]
        if highest is not None and self.max_score < highest:
            raise ValidationError({
                "max_score": f"A student already has {highest:g}. Correct that grade first, "
                f"or keep the maximum at {highest:g} or more."
            })


class Enrollment(models.Model):
    """A student enrolled in an offering.

    The student is the project's user model for now; switch the FK if a
    dedicated Student model is introduced. PROTECT keeps a user with
    enrollments from being deleted by accident.
    """

    offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="enrollments"
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="enrollments"
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=["offering", "student"], name="uniq_enrollment"),
        )

    def clean(self):
        super().clean()
        refuse_moving_graded(self, "offering_id", lambda: self.grades.all())

    def __str__(self):
        return f"{self.student} -> {self.offering}"


class Grade(models.Model):
    """A student's score on one assessment (one grade per enrollment/assessment).

    No row means the grade is not entered yet and the assessment is left out
    of the calculation. An absent student has a row with status ABSENT and
    score 0, which counts as 0 (#72).
    """

    class Status(models.TextChoices):
        GRADED = "graded", _("Graded")
        ABSENT = "absent", _("Absent")

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="grades")
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="grades")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.GRADED)
    # blank=True so a form can leave it empty for an absent student; clean()
    # fills in 0 or asks for a score. The column stays NOT NULL.
    score = models.DecimalField(
        max_digits=6, decimal_places=2, blank=True, validators=[MinValueValidator(0)]
    )
    # The offering's term: grades are partitioned by it (#33). Set from the
    # enrollment on save; the database refuses a term that does not match.
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name="grades", editable=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["enrollment", "assessment"],
                name="uniq_grade",
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=0),
                name="grade_score_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["graded", "absent"]),
                name="grade_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="absent") | models.Q(score=0),
                name="grade_absent_is_zero",
            ),
        )
    @classmethod
    def from_db(cls, db, field_names, values):
        grade = super().from_db(db, field_names, values)
        grade._saved_term_id = grade.__dict__.get("term_id")
        return grade

    def save(self, *args, **kwargs):
        if self.term_id is None:
            self.term_id = Enrollment.objects.values_list("offering__term_id", flat=True).get(pk=self.enrollment_id)
        saved = getattr(self, "_saved_term_id", None)
        if not self._state.adding and saved is not None and self.term_id != saved:
            # The row is in its term's partition; an UPDATE could not move it.
            raise ValueError("A grade cannot move to another term. Delete it and enter it in the other course.")
        super().save(*args, **kwargs)
        self._saved_term_id = self.term_id

    def _do_update(self, base_qs, *args, **kwargs):
        # Django updates by id alone, and PostgreSQL then plans and locks every
        # partition: saving a class's grades took about three times as long.
        # With the term the UPDATE touches one partition (#33).
        term_id = getattr(self, "_saved_term_id", None) or self.term_id
        return super()._do_update(base_qs.filter(term_id=term_id), *args, **kwargs)

    def __str__(self):
        shown = "absent" if self.status == self.Status.ABSENT else self.score
        return f"{self.enrollment} / {self.assessment.name}: {shown}"

    def clean(self):
        """Cross-field checks. Runs in admin and on full_clean(), not on save()."""
        if self.status == self.Status.ABSENT:
            if self.score is None:
                self.score = Decimal(0)
            elif self.score != 0:
                raise ValidationError({"score": "An absent student's score must be 0."})
        elif self.score is None:
            raise ValidationError({"score": "Enter a score or mark the student absent."})
        super().clean()
        if not (self.enrollment_id and self.assessment_id):
            return

        if self.enrollment.offering_id != self.assessment.offering_id:
            raise ValidationError(
                "Enrollment and assessment must belong to the same offering."
            )

        # A grade lives in its term's partition and stays there (#33).
        term_id = self.enrollment.offering.term_id
        saved = getattr(self, "_saved_term_id", None)
        if self.pk is not None and saved is not None and saved != term_id:
            raise ValidationError({
                "enrollment": "A grade cannot move to another term. Delete it and enter it in the other course.",
            })
        self.term_id = term_id

        if self.score is not None and self.score > self.assessment.max_score:
            raise ValidationError({
                "score": f"Score must not exceed {self.assessment.max_score}."
            })


class AssessmentLOWeight(models.Model):
    """How much an assessment contributes to a learning outcome (weight in [0, 1]).

    Whether the weights of one LO sum to 1 is not enforced here; that belongs
    to the calculation layer.
    """

    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="lo_weights")
    learning_outcome = models.ForeignKey(
        LearningOutcome, on_delete=models.CASCADE, related_name="assessment_weights"
    )
    weight = models.DecimalField(
        max_digits=5, decimal_places=4,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["assessment", "learning_outcome"],
                name="uniq_assessment_lo",
            ),
            models.CheckConstraint(
                condition=models.Q(weight__gte=0, weight__lte=1),
                name="assessment_lo_weight_range",
            ),
        )

    def __str__(self):
        return f"{self.assessment.name} -> {self.learning_outcome.code}: {self.weight}"

    def clean(self):
        """The assessment and the LO must belong to the same offering."""
        super().clean()
        if not (self.assessment_id and self.learning_outcome_id):
            return
        if self.assessment.offering_id != self.learning_outcome.offering_id:
            raise ValidationError(
                "Assessment and learning outcome must belong to the same offering."
            )



class LOPOWeight(models.Model):
    """An LO's contribution level to a PO component, on an integer scale from 1 to 5."""

    learning_outcome = models.ForeignKey(
        LearningOutcome,
        on_delete=models.CASCADE,
        related_name="po_weights",
    )
    component = models.ForeignKey(
        POComponent,
        on_delete=models.CASCADE,
        related_name="lo_weights",
    )
    weight = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["learning_outcome", "component"],
                name="uniq_lo_component",
            ),
            models.CheckConstraint(
                condition=models.Q(weight__gte=1, weight__lte=5),
                name="lo_po_weight_range",
            ),
        )

    def __str__(self):
        return (
            f"{self.learning_outcome.code} -> "
            f"{self.component}: {self.weight}"
        )
class GradeChange(models.Model):
    class Action(models.TextChoices):
        CREATED = "created", _("Created")
        UPDATED = "updated", _("Updated")
        DELETED = "deleted", _("Deleted")

    grade_id = models.PositiveBigIntegerField(db_index=True)
    action = models.CharField(max_length=10, choices=Action.choices)
    changed_at = models.DateTimeField(db_index=True)
    changed_by = models.CharField(max_length=150, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ("-changed_at", "-pk")


class SeenScores(models.Model):
    """The PO scores a student saw on their own profile last time (#52).

    The profile compares today's scores with these, says in one line which PO
    moved and by how much, then stores today's. Scores as shown, rounded to
    one decimal, keyed by PO code.
    """

    student = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="seen_scores",
    )
    scores = models.JSONField(default=dict)
    seen_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.student}: {self.scores}"


class POAction(models.Model):
    """What the department plans for a PO below target: MÜDEK's closing the loop.

    One current note per PO, written by the head on the department overview.
    The score that prompted it is kept with it, so next term shows whether
    the action helped.
    """

    program_outcome = models.OneToOneField(ProgramOutcome, on_delete=models.CASCADE, related_name="action")
    text = models.TextField()
    score_then = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.program_outcome.code}: {self.text[:40]}"


def _scan_token():
    import secrets

    return secrets.token_urlsafe(18)


class ScanSession(models.Model):
    """Reading cover sheets with a phone: one session per assessment and sitting.

    The instructor opens it on a computer; the phone joins with the token in a
    QR code, without signing in, until the session is a day old. Only numbers
    and small crops of the score boxes reach the server, never the photo.
    """

    token = models.CharField(max_length=40, unique=True, default=_scan_token)
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="scan_sessions")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    question_max = models.JSONField()  # the most points per question, e.g. [15, 17, 16]
    # The exam's own cover pages, read by Claude (cover.py). The first one says what the parts are.
    covers = models.BooleanField(default=False)
    parts = models.JSONField(default=list, blank=True)  # labels, e.g. ["A", "B1"]; empty means Q1, Q2
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.assessment} scan {self.created_at:%Y-%m-%d %H:%M}"

    @property
    def labels(self):
        return self.parts or [f"Q{i + 1}" for i in range(len(self.question_max))]

    @property
    def columns(self):
        return list(zip(self.labels, self.question_max, strict=True))


class ScanSheet(models.Model):
    """What the phone read on one student's cover sheet, and what the instructor corrected."""

    session = models.ForeignKey(ScanSession, on_delete=models.CASCADE, related_name="sheets")
    student_number = models.CharField(max_length=150)
    name = models.CharField(max_length=150, blank=True)  # as written on a cover page
    scores = models.JSONField()  # one per question: a number, or None for an empty box
    written_total = models.FloatField(null=True, blank=True)
    confidence = models.JSONField()  # per question then the total, 0 to 1
    crops = models.JSONField(default=list)  # small PNG data URLs of the boxes, same order
    edited = models.JSONField(default=list)  # question indexes the instructor typed
    absent = models.BooleanField(default=False)  # did not sit the exam; the marks are then empty
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = (models.UniqueConstraint(fields=["session", "student_number"], name="one_sheet_per_student"),)

    def __str__(self):
        return f"{self.student_number}: {self.scores}"


class QuestionScore(models.Model):
    """What the questions of an exam say about one LO for one student, in percent (question_scores.py)."""

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name="question_scores")
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="question_scores")
    learning_outcome = models.ForeignKey(LearningOutcome, on_delete=models.CASCADE, related_name="question_scores")
    score = models.DecimalField(max_digits=18, decimal_places=15)
    grade_score = models.DecimalField(max_digits=7, decimal_places=2)  # the course mark it belongs to

    class Meta:
        constraints = (models.UniqueConstraint(fields=["enrollment", "assessment", "learning_outcome"], name="one_question_score"),)

    def __str__(self):
        return f"{self.enrollment_id}, {self.assessment_id}, {self.learning_outcome_id}: {self.score}"


class PlanItem(models.Model):
    """One line of a course's weekly plan: a lecture, or something handed in or sat on a day."""

    class Kind(models.TextChoices):
        LECTURE = "lecture", _("Lecture")
        HOMEWORK = "homework", _("Homework")
        PROJECT = "project", _("Project")
        EXAM = "exam", _("Exam")

    offering = models.ForeignKey(CourseOffering, on_delete=models.CASCADE, related_name="plan")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    week = models.PositiveSmallIntegerField(null=True, blank=True, help_text="The course's own week number, for a lecture.")
    date = models.DateField(help_text="The day of the lecture or exam, or the day it is due.")
    given_on = models.DateField(null=True, blank=True, help_text="For homework: the day it is handed out.")
    title = models.CharField(max_length=200)
    title_tr = models.CharField(max_length=200, blank=True)
    # The syllabus it was read from. Deleting the file takes its days off the calendar.
    source = models.ForeignKey("CourseFile", null=True, blank=True, editable=False, on_delete=models.CASCADE, related_name="days")

    class Meta:
        ordering = ("date", "kind", "pk")

    def __str__(self):
        return f"{self.offering} / {self.date} {self.title}"

    def clean(self):
        if self.given_on and self.given_on > self.date:
            raise ValidationError({"given_on": "It cannot be handed out after the day it is due."})


class CourseFile(models.Model):
    """A file an instructor put on a course: the syllabus, a homework sheet, notes, or a solution.

    Kept in the database, because the server's own disk is emptied at every deploy.
    """

    class Kind(models.TextChoices):
        SYLLABUS = "syllabus", _("Syllabus")
        HOMEWORK = "homework", _("Homework")
        MATERIAL = "material", _("Course material")
        SOLUTION = "solution", _("Solution, instructors only")

    offering = models.ForeignKey(CourseOffering, on_delete=models.CASCADE, related_name="files")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=150)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    data = models.BinaryField()
    # What Claude read in a syllabus, until the instructor puts it on the calendar (agent.py).
    found = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("kind", "-created_at", "-pk")

    def __str__(self):
        return f"{self.offering} / {self.name}"


class MarkReminder(models.Model):
    """The head asked for the marks of this work; its instructors see it on their first page until the marks are in."""

    assessment = models.OneToOneField(Assessment, on_delete=models.CASCADE, related_name="reminder")
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    sent_at = models.DateTimeField()

    def __str__(self):
        return f"{self.assessment} / {self.sent_at:%Y-%m-%d}"


class HeadRequest(models.Model):
    """What the head asks an instructor to complete before an accreditation visit; on their first page until they say it is done."""

    to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="head_requests")
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField()
    sent_at = models.DateTimeField()
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (models.UniqueConstraint(fields=["to"], condition=models.Q(done_at=None), name="uniq_open_head_request"),)

    def __str__(self):
        return f"{self.to} / {self.sent_at:%Y-%m-%d}"


class GraduatingStudent(models.Model):
    """A student on the head's list of the class about to graduate (MÜDEK 3.3.3)."""

    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="graduating")
    year = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ("student__username",)

    def __str__(self):
        return f"{self.student} / {self.year}"


class CourseSyllabus(models.Model):
    """What the university's catalogue says about a course, in both languages (bologna.fetch_details, course_syllabus.py)."""

    course = models.OneToOneField(Course, on_delete=models.CASCADE, related_name="syllabus")
    data = models.JSONField()
    read_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.course.code}, catalogue"


class DepartmentTarget(models.Model):
    """The score the department wants every outcome to reach. Every change is a row, the newest is in force (target.py)."""

    value = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(100)])
    reason = models.TextField(blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    changed_at = models.DateTimeField()

    def __str__(self):
        return f"{self.value} from {self.changed_at:%Y-%m-%d}"
