from django.db import migrations


def populate_role_codes(apps, schema_editor):
    Role = apps.get_model('core', 'Role')
    mapping = {
        'Администратор': 'admin',
        'Инструктор': 'instructor',
        'Ученик': 'student',
    }
    for role in Role.objects.filter(code__isnull=True):
        if role.name in mapping:
            role.code = mapping[role.name]
            role.save(update_fields=['code'])


def clear_role_codes(apps, schema_editor):
    Role = apps.get_model('core', 'Role')
    Role.objects.update(code=None)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_car_enrollment_deleted_at_enrollment_grade_and_more'),
    ]

    operations = [
        migrations.RunPython(populate_role_codes, clear_role_codes),
    ]