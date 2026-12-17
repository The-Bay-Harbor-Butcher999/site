from django.db import migrations

VIEW_SQL = """
CREATE VIEW v_attendance_report AS
SELECT
    l.lesson_date AS lesson_date,
    g.number AS group_number,
    i.full_name AS instructor_name,
    COUNT(DISTINCT l.id) AS total_lessons,
    SUM(CASE WHEN e.status = 'Проведена' THEN 1 ELSE 0 END) AS attended_count,
    SUM(CASE WHEN e.status = 'Неявка' THEN 1 ELSE 0 END) AS no_show_count
FROM lessons l
JOIN groups g ON l.group_id = g.id
JOIN instructors i ON l.instructor_id = i.id
LEFT JOIN enrollments e ON e.lesson_id = l.id AND e.deleted_at IS NULL
WHERE l.lesson_date <= date('now', 'localtime')
GROUP BY l.lesson_date, g.number, i.full_name
"""


def create_view(apps, schema_editor):
    schema_editor.execute("DROP VIEW IF EXISTS v_attendance_report")
    schema_editor.execute(VIEW_SQL)


def drop_view(apps, schema_editor):
    schema_editor.execute("DROP VIEW IF EXISTS v_attendance_report")


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_enrollment_practice_constraints'),
    ]

    operations = [
        migrations.RunPython(create_view, drop_view),
    ]