"""An LO takes the score its own questions give it, where the marks per question are known.

refresh_scores() of migration 0014 with one change: the question score of the
student, exam and LO stands in for the percentage of the whole exam while it
belongs to the grade that counts. grading/services.py does the same in Python.
"""

from importlib import import_module

import django.db.models.deletion
from django.db import migrations, models


PREVIOUS = import_module("grading.migrations.0014_retake_and_makeup").REFRESH
WHOLE = "sum(g.score / a.max_score * 100 * alw.weight) / sum(alw.weight)"
JOINED = "         AND lo.offering_id = e.offering_id\n    WHERE e.offering_id = ANY(p_offerings)"
if PREVIOUS.count(WHOLE) != 1 or PREVIOUS.count(JOINED) != 1:
    raise RuntimeError("refresh_scores() in migration 0014 is not the one this migration changes")
REFRESH = PREVIOUS.replace(WHOLE, "sum(coalesce(q.score, g.score / a.max_score * 100) * alw.weight) / sum(alw.weight)").replace(JOINED, """\
         AND lo.offering_id = e.offering_id
    LEFT JOIN grading_questionscore q ON q.enrollment_id = e.id AND q.assessment_id = a.id
         AND q.learning_outcome_id = lo.id AND q.grade_score = g.score
    WHERE e.offering_id = ANY(p_offerings)""")


class Migration(migrations.Migration):

    dependencies = [
        ('grading', '0025_mark_sheet'),
    ]

    operations = [
        migrations.CreateModel(
            name='QuestionScore',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('score', models.DecimalField(decimal_places=15, max_digits=18)),
                ('grade_score', models.DecimalField(decimal_places=2, max_digits=7)),
                ('assessment', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='question_scores', to='grading.assessment')),
                ('enrollment', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='question_scores', to='grading.enrollment')),
                ('learning_outcome', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='question_scores', to='grading.learningoutcome')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('enrollment', 'assessment', 'learning_outcome'), name='one_question_score')],
            },
        ),
        migrations.RunSQL(sql=REFRESH, reverse_sql=PREVIOUS),
    ]
