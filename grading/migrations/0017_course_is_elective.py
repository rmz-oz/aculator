from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('grading', '0016_po_action')]
    operations = [
        migrations.AddField(
            model_name='course', name='is_elective',
            field=models.BooleanField(default=False),
        ),
    ]
