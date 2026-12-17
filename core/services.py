from datetime import datetime, date, timedelta
from decimal import Decimal
from django.db import transaction, IntegrityError
from django.db.models import Sum, Avg
from django.core.exceptions import ValidationError
from .models import Lesson, Enrollment, Student, Group, Instructor, Car


def lesson_start(lesson_date, lesson_time):
    return datetime.combine(lesson_date, lesson_time)


def intervals_overlap(s1, e1, s2, e2):
    return s1 < e2 and s2 < e1


def check_lesson_conflicts(lesson_date, lesson_time, duration_hours,
                           instructor_id=None, car_id=None, place=None,
                           group_id=None, exclude_id=None):
    conflicts = []
    dur = float(duration_hours or 2)
    start = lesson_start(lesson_date, lesson_time)
    end = start + timedelta(hours=dur)

    qs = Lesson.objects.filter(lesson_date=lesson_date).select_related(
        'instructor', 'car', 'group'
    )
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)

    for l in qs:
        ls = lesson_start(l.lesson_date, l.lesson_time)
        le = ls + timedelta(hours=float(l.duration_hours or 2))
        if not intervals_overlap(start, end, ls, le):
            continue
        t = f"{l.lesson_time.strftime('%H:%M')}–{le.strftime('%H:%M')}"
        if instructor_id and l.instructor_id == int(instructor_id):
            conflicts.append(
                f"Инструктор {l.instructor.full_name} занят {l.lesson_date.strftime('%d.%m.%Y')} {t} (место: {l.place})."
            )
        if car_id and l.car_id and l.car_id == int(car_id):
            conflicts.append(
                f"Автомобиль {l.car} занят {l.lesson_date.strftime('%d.%m.%Y')} {t}."
            )
        if place and l.place and l.place.strip().lower() == place.strip().lower():
            conflicts.append(
                f"Учебный класс/место «{place}» занято {l.lesson_date.strftime('%d.%m.%Y')} {t}."
            )
        if group_id and l.group_id == int(group_id):
            conflicts.append(
                f"Группа №{l.group.number} уже имеет занятие {l.lesson_date.strftime('%d.%m.%Y')} {t}."
            )
    return conflicts


def create_enrollment_safe(student, lesson, user, comment=''):
    if student.status != 'Активен':
        raise ValidationError('Запись доступна только для учеников в статусе «Активен».')
    if lesson_start(lesson.lesson_date, lesson.lesson_time) <= datetime.now():
        raise ValidationError('Нельзя записаться на прошедшее занятие.')
    if student.group_id != lesson.group_id:
        raise ValidationError('Ученик может записаться только на занятие своей группы.')
    if lesson.type == 'Практика' and lesson.car and lesson.car.status == 'В ремонте':
        raise ValidationError('Автомобиль в ремонте — запись на это занятие невозможна.')

    with transaction.atomic():
        locked_lesson = Lesson.objects.select_for_update().select_related(
            'car', 'instructor', 'group'
        ).get(pk=lesson.pk)

        if locked_lesson.type == 'Практика':
            occupied = Enrollment.objects.filter(
                lesson=locked_lesson,
                is_practice=True,
                deleted_at__isnull=True,
            ).exclude(status=Enrollment.STATUS_CANCELLED).exists()
            if occupied:
                raise ValidationError('На это практическое занятие уже записан ученик. Выберите другой слот.')

        duplicate = Enrollment.objects.filter(
            student=student,
            lesson=locked_lesson,
            deleted_at__isnull=True,
        ).exclude(status=Enrollment.STATUS_CANCELLED).exists()
        if duplicate:
            raise ValidationError('Ученик уже записан на это занятие.')

        try:
            enrollment = Enrollment.objects.create(
                student=student,
                lesson=locked_lesson,
                status=Enrollment.STATUS_CREATED,
                comment=comment,
            )
        except IntegrityError:
            raise ValidationError('Запись не выполнена: слот уже занят другим учеником.')

        from .models import EnrollmentHistory, EnrollmentComment
        EnrollmentHistory.objects.create(
            enrollment=enrollment,
            old_status='',
            new_status=Enrollment.STATUS_CREATED,
            changed_by=user,
        )
        if comment:
            EnrollmentComment.objects.create(
                enrollment=enrollment,
                author=user,
                text=comment,
            )
    return enrollment


def student_stats(student):
    enrs = Enrollment.objects.filter(student=student, deleted_at__isnull=True)
    practice_hours = enrs.filter(
        status=Enrollment.STATUS_COMPLETED,
        lesson__type='Практика',
    ).aggregate(h=Sum('lesson__duration_hours'))['h'] or Decimal('0')
    theory_hours = enrs.filter(
        status=Enrollment.STATUS_COMPLETED,
        lesson__type='Теория',
    ).aggregate(h=Sum('lesson__duration_hours'))['h'] or Decimal('0')
    no_shows = enrs.filter(status=Enrollment.STATUS_NO_SHOW).count()
    avg_grade = enrs.filter(grade__isnull=False).aggregate(a=Avg('grade'))['a']
    upcoming = enrs.filter(
        lesson__lesson_date__gte=date.today(),
    ).exclude(
        status__in=[Enrollment.STATUS_CANCELLED, Enrollment.STATUS_NO_SHOW]
    ).order_by('lesson__lesson_date', 'lesson__lesson_time')[:5]

    norm_practice = student.group.practice_hours_norm
    norm_theory = student.group.theory_hours_norm
    percent = int(min(100, (float(practice_hours) / norm_practice * 100))) if norm_practice else 0

    return {
        'student': student,
        'practice_hours': practice_hours,
        'theory_hours': theory_hours,
        'norm_practice': norm_practice,
        'norm_theory': norm_theory,
        'percent': percent,
        'no_shows': no_shows,
        'avg_grade': avg_grade,
        'upcoming': upcoming,
    }


def exam_eligible_students():
    result = []
    for student in Student.objects.filter(status='Активен').select_related('group'):
        stats = student_stats(student)
        norm = student.group.practice_hours_norm
        if norm and stats['practice_hours'] >= norm:
            result.append(stats)
    return result


def batch_create_slots(*, instructor, car, group, weekdays, times,
                       date_from, date_to, place, duration_hours):
    created = []
    skipped = []
    weekdays = set(int(w) for w in weekdays)
    dur = float(duration_hours or 2)

    if car.status == 'В ремонте':
        raise ValidationError('Автомобиль в ремонте — создание слотов невозможно.')

    current = date_from
    while current <= date_to:
        if current.weekday() in weekdays:
            for t in times:
                conflicts = check_lesson_conflicts(
                    current, t, dur,
                    instructor_id=instructor.id,
                    car_id=car.id,
                    place=place,
                    group_id=group.id,
                )
                if conflicts:
                    skipped.append({
                        'date': current,
                        'time': t,
                        'reasons': conflicts,
                    })
                    continue
                Lesson.objects.create(
                    lesson_date=current,
                    lesson_time=t,
                    type='Практика',
                    instructor=instructor,
                    group=group,
                    car=car,
                    place=place,
                    duration_hours=dur,
                )
                created.append({'date': current, 'time': t})
        current += timedelta(days=1)
    return created, skipped


def is_enrollment_participant(user, enrollment):
    if user.is_admin:
        return True
    if user.is_student and user.student_id and enrollment.student_id == user.student_id:
        return True
    if user.is_instructor and user.instructor_id and enrollment.lesson.instructor_id == user.instructor_id:
        return True
    return False