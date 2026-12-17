from django.db import migrations, models


def fill_is_practice(apps, schema_editor):
    Enrollment = apps.get_model('core', 'Enrollment')
    for e in Enrollment.objects.select_related('lesson').all():
        if e.lesson and e.lesson.type == 'Практика':
            e.is_practice = True
            e.save(update_fields=['is_practice'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_report_view_and_role_codes'),
    ]

    operations = [
        migrations.AddField(
            model_name='enrollment',
            name='is_practice',
            field=models.BooleanField(db_index=True, default=False, verbose_name='Практическое занятие'),
        ),
        migrations.RunPython(fill_is_practice, migrations.RunPython.noop),
        migrations.AlterUniqueTogether(
            name='enrollment',
            unique_together=set(),
        ),
        migrations.AddConstraint(
            model_name='enrollment',
            constraint=models.UniqueConstraint(
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(status='Отменена'),
                fields=('student', 'lesson'),
                name='uniq_active_student_lesson',
            ),
        ),
        migrations.AddConstraint(
            model_name='enrollment',
            constraint=models.UniqueConstraint(
                condition=models.Q(deleted_at__isnull=True, is_practice=True) & ~models.Q(status='Отменена'),
                fields=('lesson',),
                name='uniq_one_student_per_practice',
            ),
        ),
    ]