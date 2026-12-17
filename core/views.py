import csv
from datetime import datetime, date
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib import messages
from django.db import connection, IntegrityError
from django.http import HttpResponse
from django.core.cache import cache
from django.views.decorators.http import require_POST
from django.utils import timezone
import openpyxl

from .models import (
    Role, Group, Student, Instructor, Car, User,
    Lesson, Enrollment, EnrollmentHistory, EnrollmentComment
)
from . import forms, services


def login_view(request):
    if request.user.is_authenticated:
        return redirect('enrollment_list')
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        if not username or not password:
            messages.error(request, 'Введите логин и пароль.')
            return render(request, 'core/login.html')

        key = f"login_fail_{username}_{request.META.get('REMOTE_ADDR', '')}"
        fails = cache.get(key, 0)
        if fails >= 5:
            messages.error(request, 'Слишком много попыток входа. Попробуйте через 15 минут.')
            return render(request, 'core/login.html')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            cache.delete(key)
            login(request, user)
            return redirect('enrollment_list')
        cache.set(key, fails + 1, 900)
        messages.error(request, 'Неверный логин или пароль.')
    return render(request, 'core/login.html')


@require_POST
def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def password_change_view(request):
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, 'Пароль успешно изменён.')
            return redirect('enrollment_list')
    else:
        form = PasswordChangeForm(request.user)
    return render(request, 'core/password_change.html', {'form': form})


@login_required
def enrollment_list(request):
    user = request.user
    qs = Enrollment.objects.select_related(
        'student', 'student__group', 'lesson', 'lesson__instructor',
        'lesson__group', 'lesson__car'
    ).filter(deleted_at__isnull=True).order_by('-lesson__lesson_date', '-lesson__lesson_time')

    if user.is_instructor and user.instructor:
        qs = qs.filter(lesson__instructor=user.instructor)
    elif user.is_student and user.student:
        qs = qs.filter(student=user.student)
    elif not user.is_admin:
        qs = qs.none()

    status_filter = request.GET.get('status', '')
    instructor_filter = request.GET.get('instructor', '')
    date_filter = request.GET.get('date', '')

    if status_filter:
        qs = qs.filter(status=status_filter)
    if instructor_filter:
        qs = qs.filter(lesson__instructor_id=instructor_filter)
    if date_filter:
        qs = qs.filter(lesson__lesson_date=date_filter)

    return render(request, 'core/enrollment_list.html', {
        'enrollments': qs,
        'instructors': Instructor.objects.all(),
        'statuses': Enrollment.STATUS_CHOICES,
        'status_filter': status_filter,
        'instructor_filter': instructor_filter,
        'date_filter': date_filter,
    })


@login_required
def enrollment_create(request):
    user = request.user
    if not (user.is_admin or user.is_student):
        messages.error(request, 'У вашей роли нет прав на создание записи.')
        return redirect('enrollment_list')

    if user.is_student:
        if not user.student:
            messages.error(request, 'Профиль ученика не привязан к учётной записи.')
            return redirect('enrollment_list')
        students = Student.objects.filter(id=user.student.id)
        lessons = Lesson.objects.filter(
            group=user.student.group,
            lesson_date__gte=date.today(),
        ).select_related('instructor', 'group', 'car').order_by('lesson_date', 'lesson_time')
    else:
        students = Student.objects.select_related('group').filter(status='Активен')
        lessons = Lesson.objects.filter(lesson_date__gte=date.today()).select_related(
            'instructor', 'group', 'car'
        ).order_by('lesson_date', 'lesson_time')

    preselected_lesson = request.GET.get('lesson_id', '')

    if request.method == 'POST':
        student_id = user.student.id if user.is_student else request.POST.get('student_id')
        lesson_id = request.POST.get('lesson_id')
        comment = request.POST.get('comment', '').strip()

        student = get_object_or_404(Student, id=student_id)
        lesson = get_object_or_404(Lesson, id=lesson_id)

        try:
            enrollment = services.create_enrollment_safe(student, lesson, user, comment)
            messages.success(request, f'Запись №{enrollment.id} успешно создана.')
            return redirect('enrollment_detail', pk=enrollment.id)
        except Exception as e:
            messages.error(request, str(e))

    return render(request, 'core/enrollment_form.html', {
        'students': students,
        'lessons': lessons,
        'preselected_lesson': preselected_lesson,
    })


@login_required
def enrollment_detail(request, pk):
    enrollment = get_object_or_404(
        Enrollment.objects.select_related(
            'student', 'student__group', 'lesson', 'lesson__instructor',
            'lesson__group', 'lesson__car'
        ).filter(deleted_at__isnull=True),
        pk=pk,
    )
    user = request.user
    if not services.is_enrollment_participant(user, enrollment):
        messages.error(request, 'Доступ запрещён.')
        return redirect('enrollment_list')

    lesson_dt = datetime.combine(enrollment.lesson.lesson_date, enrollment.lesson.lesson_time)
    hours_left = (lesson_dt - datetime.now()).total_seconds() / 3600

    allowed_actions = []
    if enrollment.status == Enrollment.STATUS_CREATED:
        if user.is_admin or (user.is_instructor and enrollment.lesson.instructor_id == user.instructor_id):
            allowed_actions.append(('Подтверждена', 'Подтвердить запись', 'btn-success'))
        if user.is_admin:
            allowed_actions.append(('Отменена', 'Отменить запись', 'btn-danger'))
        elif user.is_student and enrollment.student_id == user.student_id and hours_left >= 24:
            allowed_actions.append(('Отменена', 'Отменить запись', 'btn-danger'))

    elif enrollment.status == Enrollment.STATUS_CONFIRMED:
        if user.is_admin or (user.is_instructor and enrollment.lesson.instructor_id == user.instructor_id):
            allowed_actions.append(('Проведена', 'Отметить: Проведена', 'btn-primary'))
            allowed_actions.append(('Неявка', 'Отметить: Неявка', 'btn-warning'))
        if user.is_admin:
            allowed_actions.append(('Отменена', 'Отменить запись', 'btn-danger'))
        elif user.is_student and enrollment.student_id == user.student_id and hours_left >= 24:
            allowed_actions.append(('Отменена', 'Отменить запись', 'btn-danger'))

    can_grade = (
        enrollment.status == Enrollment.STATUS_COMPLETED and
        (user.is_admin or (user.is_instructor and enrollment.lesson.instructor_id == user.instructor_id))
    )

    return render(request, 'core/enrollment_detail.html', {
        'enrollment': enrollment,
        'allowed_actions': allowed_actions,
        'hours_left': round(hours_left, 1),
        'can_grade': can_grade,
        'grade_choices': [(2, '2'), (3, '3'), (4, '4'), (5, '5')],
    })


@login_required
def enrollment_change_status(request, pk):
    if request.method != 'POST':
        return redirect('enrollment_detail', pk=pk)

    enrollment = get_object_or_404(Enrollment, pk=pk, deleted_at__isnull=True)
    if not services.is_enrollment_participant(request.user, enrollment):
        messages.error(request, 'Доступ запрещён.')
        return redirect('enrollment_list')

    new_status = request.POST.get('new_status')
    user = request.user
    old_status = enrollment.status

    lesson_dt = datetime.combine(enrollment.lesson.lesson_date, enrollment.lesson.lesson_time)
    hours_left = (lesson_dt - datetime.now()).total_seconds() / 3600

    valid = False
    if old_status == Enrollment.STATUS_CREATED:
        if new_status == Enrollment.STATUS_CONFIRMED and (
            user.is_admin or (user.is_instructor and enrollment.lesson.instructor_id == user.instructor_id)
        ):
            valid = True
        elif new_status == Enrollment.STATUS_CANCELLED:
            if user.is_admin:
                valid = True
            elif user.is_student and enrollment.student_id == user.student_id and hours_left >= 24:
                valid = True
    elif old_status == Enrollment.STATUS_CONFIRMED:
        if new_status in (Enrollment.STATUS_COMPLETED, Enrollment.STATUS_NO_SHOW) and (
            user.is_admin or (user.is_instructor and enrollment.lesson.instructor_id == user.instructor_id)
        ):
            valid = True
        elif new_status == Enrollment.STATUS_CANCELLED:
            if user.is_admin:
                valid = True
            elif user.is_student and enrollment.student_id == user.student_id and hours_left >= 24:
                valid = True

    if not valid:
        messages.error(request, f'Недопустимый переход из «{old_status}» в «{new_status}» или недостаточно прав.')
        return redirect('enrollment_detail', pk=pk)

    enrollment.status = new_status
    enrollment.save()
    EnrollmentHistory.objects.create(
        enrollment=enrollment,
        old_status=old_status,
        new_status=new_status,
        changed_by=user,
    )
    messages.success(request, f'Статус изменён на «{new_status}».')
    return redirect('enrollment_detail', pk=pk)


@login_required
@require_POST
def enrollment_set_grade(request, pk):
    enrollment = get_object_or_404(Enrollment, pk=pk, deleted_at__isnull=True)
    user = request.user
    if not (user.is_admin or (user.is_instructor and enrollment.lesson.instructor_id == user.instructor_id)):
        messages.error(request, 'Нет прав на выставление оценки.')
        return redirect('enrollment_detail', pk=pk)
    grade = request.POST.get('grade')
    if grade not in ('2', '3', '4', '5'):
        messages.error(request, 'Некорректная оценка.')
    else:
        enrollment.grade = int(grade)
        enrollment.save(update_fields=['grade'])
        messages.success(request, 'Оценка сохранена.')
    return redirect('enrollment_detail', pk=pk)


@login_required
def enrollment_add_comment(request, pk):
    if request.method == 'POST':
        enrollment = get_object_or_404(Enrollment, pk=pk, deleted_at__isnull=True)
        if not services.is_enrollment_participant(request.user, enrollment):
            messages.error(request, 'Комментировать запись могут только её участники и администратор.')
            return redirect('enrollment_list')
        text = request.POST.get('text', '').strip()
        if text:
            EnrollmentComment.objects.create(
                enrollment=enrollment,
                author=request.user,
                text=text,
            )
            messages.success(request, 'Комментарий добавлен.')
    return redirect('enrollment_detail', pk=pk)


@login_required
@require_POST
def enrollment_delete(request, pk):
    if not request.user.is_admin:
        messages.error(request, 'Удаление записей доступно только администратору.')
        return redirect('enrollment_list')
    enrollment = get_object_or_404(Enrollment, pk=pk)
    enrollment.deleted_at = timezone.now()
    enrollment.save(update_fields=['deleted_at'])
    messages.success(request, 'Запись перемещена в архив (история сохранена).')
    return redirect('enrollment_list')


@login_required
def schedule_view(request):
    user = request.user
    lessons = Lesson.objects.select_related('instructor', 'group', 'car').order_by('lesson_date', 'lesson_time')

    if user.is_instructor and user.instructor:
        lessons = lessons.filter(instructor=user.instructor)
    elif user.is_student and user.student:
        lessons = lessons.filter(group=user.student.group)

    lesson_form = forms.LessonForm()
    if request.method == 'POST' and user.is_admin:
        lesson_form = forms.LessonForm(request.POST)
        if lesson_form.is_valid():
            data = lesson_form.cleaned_data
            conflicts = services.check_lesson_conflicts(
                data['lesson_date'], data['lesson_time'], data['duration_hours'],
                instructor_id=data['instructor'].id,
                car_id=data['car'].id if data.get('car') else None,
                place=data['place'],
                group_id=data['group'].id,
            )
            if conflicts:
                for c in conflicts:
                    messages.error(request, c)
            else:
                lesson_form.save()
                messages.success(request, 'Занятие добавлено в расписание.')
                return redirect('schedule')
        else:
            messages.error(request, 'Проверьте правильность заполнения формы занятия.')

    return render(request, 'core/schedule.html', {
        'lessons': lessons,
        'lesson_form': lesson_form,
        'cars': Car.objects.all(),
        'instructors': Instructor.objects.all(),
        'groups': Group.objects.all(),
    })


@login_required
def batch_slots_view(request):
    if not request.user.is_admin:
        messages.error(request, 'Доступ только для администратора.')
        return redirect('enrollment_list')

    created = skipped = None
    if request.method == 'POST':
        form = forms.BatchSlotsForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                created, skipped = services.batch_create_slots(
                    instructor=data['instructor'],
                    car=data['car'],
                    group=data['group'],
                    weekdays=data['weekdays'],
                    times=data['times'],
                    date_from=data['date_from'],
                    date_to=data['date_to'],
                    place=data['place'],
                    duration_hours=data['duration_hours'],
                )
                messages.success(
                    request,
                    f'Создано слотов: {len(created)}. Пропущено конфликтующих: {len(skipped)}.'
                )
            except Exception as e:
                messages.error(request, str(e))
        else:
            messages.error(request, 'Проверьте форму пакетного создания.')
    else:
        form = forms.BatchSlotsForm()

    return render(request, 'core/batch_slots.html', {
        'form': form,
        'created': created,
        'skipped': skipped,
    })


@login_required
def directories_view(request):
    if not request.user.is_admin:
        messages.error(request, 'Доступ только для администратора.')
        return redirect('enrollment_list')

    group_form = forms.GroupForm()
    instructor_form = forms.InstructorForm()
    student_form = forms.StudentForm()
    car_form = forms.CarForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_group':
            group_form = forms.GroupForm(request.POST)
            if group_form.is_valid():
                group_form.save()
                messages.success(request, 'Группа добавлена.')
                return redirect('directories')
            messages.error(request, 'Ошибка в форме группы: проверьте поля.')
        elif action == 'add_instructor':
            instructor_form = forms.InstructorForm(request.POST)
            if instructor_form.is_valid():
                instructor_form.save()
                messages.success(request, 'Инструктор добавлен.')
                return redirect('directories')
            messages.error(request, 'Ошибка в форме инструктора.')
        elif action == 'add_student':
            student_form = forms.StudentForm(request.POST)
            if student_form.is_valid():
                student_form.save()
                messages.success(request, 'Ученик добавлен.')
                return redirect('directories')
            messages.error(request, 'Ошибка в форме ученика.')
        elif action == 'add_car':
            car_form = forms.CarForm(request.POST)
            if car_form.is_valid():
                car_form.save()
                messages.success(request, 'Автомобиль добавлен.')
                return redirect('directories')
            messages.error(request, 'Ошибка в форме автомобиля.')

    return render(request, 'core/directories.html', {
        'groups': Group.objects.all(),
        'instructors': Instructor.objects.all(),
        'students': Student.objects.select_related('group').all(),
        'cars': Car.objects.all(),
        'group_form': group_form,
        'instructor_form': instructor_form,
        'student_form': student_form,
        'car_form': car_form,
    })


@login_required
def users_view(request):
    if not request.user.is_admin:
        messages.error(request, 'Управление пользователями доступно только администратору.')
        return redirect('enrollment_list')

    user_form = forms.UserCreateForm()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create':
            user_form = forms.UserCreateForm(request.POST)
            if user_form.is_valid():
                data = user_form.cleaned_data
                role = data['role']
                u = User(
                    username=data['username'],
                    role=role,
                    student=data.get('student'),
                    instructor=data.get('instructor'),
                )
                try:
                    if role.code == Role.CODE_ADMIN:
                        u.is_staff = True
                        u.is_superuser = True
                    u.set_password(data['password'])
                    u.save()
                except Exception as e:
                    messages.error(request, f'Не удалось создать пользователя: {e}')
                else:
                    messages.success(request, f'Пользователь {u.username} создан.')
                    return redirect('users')

            messages.error(request, 'Ошибка при создании пользователя: проверьте форму.')
        elif action == 'toggle':
            uid = request.POST.get('user_id')
            if str(request.user.id) == str(uid):
                messages.error(request, 'Нельзя заблокировать самого себя.')
            else:
                target = get_object_or_404(User, id=uid)
                target.is_active = not target.is_active
                target.save(update_fields=['is_active'])
                messages.success(request, f'Пользователь {target.username} {"заблокирован" if not target.is_active else "разблокирован"}.')
                return redirect('users')

    return render(request, 'core/users.html', {
        'users': User.objects.select_related('role', 'student', 'instructor').all(),
        'roles': Role.objects.all(),
        'students': Student.objects.all(),
        'instructors': Instructor.objects.all(),
        'user_form': user_form,
    })


@login_required
def student_list_view(request):
    if not (request.user.is_admin or request.user.is_instructor):
        messages.error(request, 'Доступ запрещён.')
        return redirect('enrollment_list')
    students = Student.objects.select_related('group').all()
    stats_list = [services.student_stats(s) for s in students]
    return render(request, 'core/student_list.html', {'stats_list': stats_list})


@login_required
def student_card_view(request, pk):
    student = get_object_or_404(Student.objects.select_related('group'), pk=pk)
    user = request.user
    if not (user.is_admin or (user.is_student and user.student_id == student.id) or user.is_instructor):
        messages.error(request, 'Доступ запрещён: вы можете видеть только свою карточку.')
        return redirect('enrollment_list')
    stats = services.student_stats(student)
    return render(request, 'core/student_card.html', {'stats': stats})


@login_required
def exam_eligibility_view(request):
    if not (request.user.is_admin or request.user.is_instructor):
        messages.error(request, 'Доступ запрещён.')
        return redirect('enrollment_list')
    eligible = services.exam_eligible_students()
    return render(request, 'core/exam_eligibility.html', {'eligible': eligible})


@login_required
def exam_export_excel(request):
    if not (request.user.is_admin or request.user.is_instructor):
        return HttpResponse('Доступ запрещён', status=403)
    eligible = services.exam_eligible_students()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Допуск к экзамену'
    ws.append(['ФИО', 'Группа', 'Практика (ч)', 'Норматив (ч)', 'Теория (ч)', 'Неявок', 'Средний балл'])
    for s in eligible:
        ws.append([
            s['student'].full_name,
            s['student'].group.number,
            float(s['practice_hours']),
            s['norm_practice'],
            float(s['theory_hours']),
            s['no_shows'],
            round(s['avg_grade'], 2) if s['avg_grade'] else '',
        ])
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="exam_eligibility.xlsx"'
    wb.save(response)
    return response


def _get_report_rows(date_from, date_to):
    query = "SELECT group_number, instructor_name, total_lessons, attended_count, no_show_count FROM v_attendance_report WHERE 1=1"
    params = []
    if date_from:
        query += " AND lesson_date >= %s"
        params.append(date_from)
    if date_to:
        query += " AND lesson_date <= %s"
        params.append(date_to)

    with connection.cursor() as cursor:
        cursor.execute(query, params)
        raw_rows = cursor.fetchall()

    summary = {}
    for g_num, instr_name, lessons_cnt, att_cnt, noshow_cnt in raw_rows:
        key = (g_num, instr_name)
        if key not in summary:
            summary[key] = {
                'group': g_num,
                'instructor': instr_name,
                'lessons': 0,
                'attended': 0,
                'no_show': 0,
            }
        summary[key]['lessons'] += lessons_cnt or 0
        summary[key]['attended'] += att_cnt or 0
        summary[key]['no_show'] += noshow_cnt or 0

    return list(summary.values())


@login_required
def report_view(request):
    if not request.user.is_admin:
        messages.error(request, 'Отчёты доступны только администратору.')
        return redirect('enrollment_list')

    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    rows = _get_report_rows(date_from, date_to)

    chart_labels = [
        f"Гр. {r['group']} ({(r['instructor'] or '').split()[0] if r['instructor'] else ''})"
        for r in rows
    ]
    chart_attended = [r['attended'] for r in rows]
    chart_noshow = [r['no_show'] for r in rows]

    return render(request, 'core/report.html', {
        'rows': rows,
        'date_from': date_from,
        'date_to': date_to,
        'chart_labels': chart_labels,
        'chart_attended': chart_attended,
        'chart_noshow': chart_noshow,
    })


@login_required
def export_csv(request):
    if not request.user.is_admin:
        return HttpResponse('Доступ запрещён', status=403)

    rows = _get_report_rows(request.GET.get('date_from', ''), request.GET.get('date_to', ''))

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="attendance_report.csv"'
    response.write('\ufeff')
    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Группа', 'Инструктор', 'Занятий', 'Посещено', 'Неявок'])
    for r in rows:
        writer.writerow([r['group'], r['instructor'], r['lessons'], r['attended'], r['no_show']])

    return response


@login_required
def export_excel(request):
    if not request.user.is_admin:
        return HttpResponse('Доступ запрещён', status=403)

    rows = _get_report_rows(request.GET.get('date_from', ''), request.GET.get('date_to', ''))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Отчёт по посещаемости'
    ws.append(['Группа', 'Инструктор', 'Занятий', 'Посещено', 'Неявок'])
    for r in rows:
        ws.append([r['group'], r['instructor'], r['lessons'], r['attended'], r['no_show']])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="attendance_report.xlsx"'
    wb.save(response)

    return response