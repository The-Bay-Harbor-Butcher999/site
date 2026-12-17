from django.test import TestCase

# Create your tests here.
from datetime import date, time, timedelta
from django.test import TestCase, Client
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.contrib.auth import authenticate

from core.models import (
    Role, Group, Student, Instructor, Car, User,
    Lesson, Enrollment, EnrollmentHistory, EnrollmentComment
)
from core import forms, services


class BaseSetup(TestCase):
    def setUp(self):
        self.r_admin = Role.objects.create(name='Администратор', code=Role.CODE_ADMIN)
        self.r_instr = Role.objects.create(name='Инструктор', code=Role.CODE_INSTRUCTOR)
        self.r_stud = Role.objects.create(name='Ученик', code=Role.CODE_STUDENT)

        self.group = Group.objects.create(
            number='101', program='Категория B', status='Обучение',
            start_date=date.today() - timedelta(days=30),
            end_date=date.today() + timedelta(days=60),
            practice_hours_norm=6, theory_hours_norm=0,
        )
        self.group2 = Group.objects.create(
            number='102', program='Категория B', status='Обучение',
            start_date=date.today() - timedelta(days=10),
            end_date=date.today() + timedelta(days=50),
            practice_hours_norm=6, theory_hours_norm=0,
        )
        self.car = Car.objects.create(plate_number='А111АА39', brand='Lada',
                                      transmission='МКПП', status='Исправен')
        self.car_broken = Car.objects.create(plate_number='Б222ББ39', brand='Kia',
                                             transmission='АКПП', status='В ремонте')
        self.instr = Instructor.objects.create(full_name='Иванов Иван Иванович',
                                               specialization='B', car='Lada')
        self.instr2 = Instructor.objects.create(full_name='Петров Пётр Петрович',
                                                specialization='B', car='Kia')
        self.st1 = Student.objects.create(full_name='Студент Один', phone='1',
                                          group=self.group, status='Активен')
        self.st2 = Student.objects.create(full_name='Студент Два', phone='2',
                                          group=self.group, status='Активен')
        self.st_expelled = Student.objects.create(full_name='Отчисленный', phone='3',
                                                  group=self.group, status='Отчислен')
        self.st_other_group = Student.objects.create(full_name='Чужая группа', phone='4',
                                                     group=self.group2, status='Активен')

        self.admin = User(username='admin', role=self.r_admin, is_staff=True, is_superuser=True)
        self.admin.set_password('AdminStrong2026!')
        self.admin.save()
        self.u_instr = User(username='instr', role=self.r_instr, instructor=self.instr)
        self.u_instr.set_password('InstrStrong2026!')
        self.u_instr.save()
        self.u_instr2 = User(username='instr2', role=self.r_instr, instructor=self.instr2)
        self.u_instr2.set_password('InstrStrong2026!')
        self.u_instr2.save()
        self.u_stud = User(username='stud', role=self.r_stud, student=self.st1)
        self.u_stud.set_password('StudStrong2026!')
        self.u_stud.save()
        self.u_stud2 = User(username='stud2', role=self.r_stud, student=self.st2)
        self.u_stud2.set_password('StudStrong2026!')
        self.u_stud2.save()

    def make_lesson(self, days_offset=1, hour=10, typ='Практика', instructor=None, car=None):
        return Lesson.objects.create(
            lesson_date=date.today() + timedelta(days=days_offset),
            lesson_time=time(hour, 0),
            type=typ,
            instructor=instructor or self.instr,
            group=self.group,
            car=car if car is not None else (self.car if typ == 'Практика' else None),
            place='Автодром',
            duration_hours=2,
        )


class PasswordTests(BaseSetup):
    def test_empty_password_rejected_by_form(self):
        form = forms.UserCreateForm(data={
            'username': 'newuser', 'password': '',
            'role': self.r_stud.id, 'student': self.st1.id,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('password', form.errors)

    def test_short_password_rejected_by_form(self):
        form = forms.UserCreateForm(data={
            'username': 'newuser', 'password': '123',
            'role': self.r_stud.id, 'student': self.st1.id,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('password', form.errors)

    def test_strong_password_accepted(self):
        form = forms.UserCreateForm(data={
            'username': 'newuser', 'password': 'StrongPass2026!',
            'role': self.r_stud.id, 'student': self.st1.id,
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_login_view_rejects_empty_password(self):
        resp = self.client.post(reverse('login'), {'username': 'stud', 'password': ''})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Введите логин и пароль')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_user_can_change_password(self):
        self.client.login(username='stud', password='StudStrong2026!')
        resp = self.client.post(reverse('password_change'), {
            'old_password': 'StudStrong2026!',
            'new_password1': 'NewStrongPass2026!',
            'new_password2': 'NewStrongPass2026!',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertIsNotNone(authenticate(username='stud', password='NewStrongPass2026!'))


class PracticeSlotTests(BaseSetup):
    def test_one_student_per_practice(self):
        lesson = self.make_lesson(typ='Практика')
        services.create_enrollment_safe(self.st1, lesson, self.admin)
        with self.assertRaises(ValidationError):
            services.create_enrollment_safe(self.st2, lesson, self.admin)

    def test_db_constraint_blocks_second_practice_enrollment(self):
        lesson = self.make_lesson(typ='Практика')
        Enrollment.objects.create(student=self.st1, lesson=lesson)
        with self.assertRaises(IntegrityError):
            Enrollment.objects.create(student=self.st2, lesson=lesson)

    def test_theory_allows_many_students(self):
        lesson = self.make_lesson(typ='Теория')
        services.create_enrollment_safe(self.st1, lesson, self.admin)
        services.create_enrollment_safe(self.st2, lesson, self.admin)
        self.assertEqual(Enrollment.objects.filter(lesson=lesson).count(), 2)

    def test_cancelled_practice_frees_slot(self):
        lesson = self.make_lesson(typ='Практика')
        e1 = services.create_enrollment_safe(self.st1, lesson, self.admin)
        e1.status = Enrollment.STATUS_CANCELLED
        e1.save()
        e2 = services.create_enrollment_safe(self.st2, lesson, self.admin)
        self.assertEqual(e2.status, Enrollment.STATUS_CREATED)


class ConflictTests(BaseSetup):
    def test_instructor_conflict(self):
        self.make_lesson(days_offset=1, hour=10, typ='Практика')
        conflicts = services.check_lesson_conflicts(
            date.today() + timedelta(days=1), time(11, 0), 2,
            instructor_id=self.instr.id,
        )
        self.assertTrue(conflicts)

    def test_no_conflict_other_time(self):
        self.make_lesson(days_offset=1, hour=10, typ='Практика')
        conflicts = services.check_lesson_conflicts(
            date.today() + timedelta(days=1), time(12, 0), 2,
            instructor_id=self.instr.id,
        )
        self.assertFalse(conflicts)

    def test_car_conflict(self):
        self.make_lesson(days_offset=1, hour=10, typ='Практика')
        conflicts = services.check_lesson_conflicts(
            date.today() + timedelta(days=1), time(10, 30), 2,
            instructor_id=self.instr2.id, car_id=self.car.id,
        )
        self.assertTrue(any('Автомобиль' in c for c in conflicts))

    def test_schedule_view_rejects_conflict(self):
        self.client.login(username='admin', password='AdminStrong2026!')
        self.make_lesson(days_offset=1, hour=10)
        resp = self.client.post(reverse('schedule'), {
            'lesson_date': (date.today() + timedelta(days=1)).isoformat(),
            'lesson_time': '11:00',
            'type': 'Практика',
            'instructor': self.instr.id,
            'group': self.group.id,
            'car': self.car.id,
            'place': 'Автодром',
            'duration_hours': '2',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            Lesson.objects.filter(lesson_date=date.today() + timedelta(days=1)).count(), 1
        )


class BatchSlotsTests(BaseSetup):
    def test_batch_creates_16_slots(self):
        start = date(2026, 1, 5)  # понедельник
        end = start + timedelta(days=27)
        created, skipped = services.batch_create_slots(
            instructor=self.instr, car=self.car, group=self.group,
            weekdays=[1, 3], times=[time(10, 0), time(12, 0)],
            date_from=start, date_to=end, place='Автодром', duration_hours=2,
        )
        self.assertEqual(len(created), 16)
        self.assertEqual(len(skipped), 0)

    def test_batch_skips_conflicts(self):
        start = date(2026, 1, 5)
        end = start + timedelta(days=27)
        services.batch_create_slots(
            instructor=self.instr, car=self.car, group=self.group,
            weekdays=[1, 3], times=[time(10, 0), time(12, 0)],
            date_from=start, date_to=end, place='Автодром', duration_hours=2,
        )
        created2, skipped2 = services.batch_create_slots(
            instructor=self.instr, car=self.car, group=self.group,
            weekdays=[1, 3], times=[time(10, 0), time(12, 0)],
            date_from=start, date_to=end, place='Автодром', duration_hours=2,
        )
        self.assertEqual(len(created2), 0)
        self.assertEqual(len(skipped2), 16)

    def test_broken_car_rejected(self):
        with self.assertRaises(ValidationError):
            services.batch_create_slots(
                instructor=self.instr, car=self.car_broken, group=self.group,
                weekdays=[1], times=[time(10, 0)],
                date_from=date(2026, 1, 5), date_to=date(2026, 1, 5),
                place='Автодром', duration_hours=2,
            )


class CarTests(BaseSetup):
    def test_lesson_form_rejects_broken_car(self):
        form = forms.LessonForm(data={
            'lesson_date': (date.today() + timedelta(days=2)).isoformat(),
            'lesson_time': '10:00',
            'type': 'Практика',
            'instructor': self.instr.id,
            'group': self.group.id,
            'car': self.car_broken.id,
            'place': 'Автодром',
            'duration_hours': '2',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('car', form.errors)

    def test_lesson_form_requires_car_for_practice(self):
        form = forms.LessonForm(data={
            'lesson_date': (date.today() + timedelta(days=2)).isoformat(),
            'lesson_time': '10:00',
            'type': 'Практика',
            'instructor': self.instr.id,
            'group': self.group.id,
            'car': '',
            'place': 'Автодром',
            'duration_hours': '2',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('car', form.errors)


class HoursAndExamTests(BaseSetup):
    def _complete_lessons(self, n=3):
        # Занятия в прошлом — создаём записи напрямую, минуя сервисную валидацию
        for i in range(n):
            lesson = self.make_lesson(days_offset=-i - 1, hour=10)
            Enrollment.objects.create(
                student=self.st1, lesson=lesson,
                status=Enrollment.STATUS_COMPLETED, grade=4,
            )

    def test_hours_counted_only_when_completed(self):
        self._complete_lessons(3)
        stats = services.student_stats(self.st1)
        self.assertEqual(stats['practice_hours'], 6)

    def test_no_show_does_not_add_hours(self):
        lesson = self.make_lesson(days_offset=-1)
        Enrollment.objects.create(student=self.st1, lesson=lesson,
                                  status=Enrollment.STATUS_NO_SHOW)
        stats = services.student_stats(self.st1)
        self.assertEqual(stats['practice_hours'], 0)
        self.assertEqual(stats['no_shows'], 1)

    def test_exam_eligibility(self):
        self._complete_lessons(3)
        eligible = services.exam_eligible_students()
        self.assertEqual(len(eligible), 1)
        self.assertEqual(eligible[0]['student'].id, self.st1.id)

    def test_student_card_access_only_own(self):
        self.client.login(username='stud', password='StudStrong2026!')
        resp = self.client.get(reverse('student_card', args=[self.st1.id]))
        self.assertEqual(resp.status_code, 200)
        resp2 = self.client.get(reverse('student_card', args=[self.st2.id]))
        self.assertEqual(resp2.status_code, 302)

class EnrollmentRulesTests(BaseSetup):
    def test_cannot_enroll_past_lesson(self):
        lesson = self.make_lesson(days_offset=-2)
        with self.assertRaises(ValidationError):
            services.create_enrollment_safe(self.st1, lesson, self.admin)

    def test_cannot_enroll_expelled(self):
        lesson = self.make_lesson(days_offset=2)
        with self.assertRaises(ValidationError):
            services.create_enrollment_safe(self.st_expelled, lesson, self.admin)

    def test_cannot_enroll_other_group(self):
        lesson = self.make_lesson(days_offset=2)
        with self.assertRaises(ValidationError):
            services.create_enrollment_safe(self.st_other_group, lesson, self.admin)

    def test_comment_only_participants(self):
        lesson = self.make_lesson(days_offset=2)
        e = services.create_enrollment_safe(self.st1, lesson, self.admin)
        self.client.login(username='stud2', password='StudStrong2026!')
        self.client.post(reverse('enrollment_add_comment', args=[e.id]), {'text': 'чужой'})
        self.assertEqual(EnrollmentComment.objects.filter(enrollment=e).count(), 0)

    def test_instructor_cannot_change_other_lesson(self):
        lesson = self.make_lesson(days_offset=2, instructor=self.instr)
        e = services.create_enrollment_safe(self.st1, lesson, self.admin)
        e.status = Enrollment.STATUS_CONFIRMED
        e.save()
        self.client.login(username='instr2', password='InstrStrong2026!')
        self.client.post(reverse('enrollment_change_status', args=[e.id]),
                         {'new_status': Enrollment.STATUS_COMPLETED})
        e.refresh_from_db()
        self.assertEqual(e.status, Enrollment.STATUS_CONFIRMED)

    def test_student_can_cancel_confirmed_24h_before(self):
        lesson = self.make_lesson(days_offset=3)
        e = services.create_enrollment_safe(self.st1, lesson, self.admin)
        e.status = Enrollment.STATUS_CONFIRMED
        e.save()
        self.client.login(username='stud', password='StudStrong2026!')
        self.client.post(reverse('enrollment_change_status', args=[e.id]),
                         {'new_status': Enrollment.STATUS_CANCELLED})
        e.refresh_from_db()
        self.assertEqual(e.status, Enrollment.STATUS_CANCELLED)


class FormValidationTests(BaseSetup):
    def test_group_dates_validated(self):
        form = forms.GroupForm(data={
            'number': '999', 'program': 'B',
            'start_date': '2026-05-01', 'end_date': '2026-04-01',
            'status': 'Обучение', 'practice_hours_norm': 56, 'theory_hours_norm': 0,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('end_date', form.errors)

    def test_duplicate_group_number(self):
        form = forms.GroupForm(data={
            'number': '101', 'program': 'B',
            'start_date': '2026-01-01', 'end_date': '2026-06-01',
            'status': 'Обучение', 'practice_hours_norm': 56, 'theory_hours_norm': 0,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('number', form.errors)

    def test_schedule_empty_instructor_no_500(self):
        self.client.login(username='admin', password='AdminStrong2026!')
        resp = self.client.post(reverse('schedule'), {
            'lesson_date': '2026-05-01',
            'lesson_time': '10:00',
            'type': 'Теория',
            'instructor': '',
            'group': self.group.id,
            'place': 'Класс',
            'duration_hours': '2',
        })
        self.assertEqual(resp.status_code, 200)


class ReportAndCsvTests(BaseSetup):
    def test_report_view_exists(self):
        with connection.cursor() as cur:
            cur.execute("SELECT 1 FROM v_attendance_report LIMIT 1")
            cur.fetchall()

    def test_report_query_works_with_data(self):
        lesson = self.make_lesson(days_offset=-3)
        Enrollment.objects.create(student=self.st1, lesson=lesson,
                                  status=Enrollment.STATUS_COMPLETED, grade=5)
        from core.views import _get_report_rows
        rows = _get_report_rows('', '')
        self.assertTrue(len(rows) >= 1)

    def test_csv_bom_only_once(self):
        lesson = self.make_lesson(days_offset=-3)
        Enrollment.objects.create(student=self.st1, lesson=lesson,
                                  status=Enrollment.STATUS_COMPLETED, grade=5)
        self.client.login(username='admin', password='AdminStrong2026!')
        resp = self.client.get(reverse('export_csv'))
        self.assertEqual(resp.status_code, 200)
        content = resp.content
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(content.count(b'\xef\xbb\xbf'), 1)

    def test_excel_export_works(self):
        self.client.login(username='admin', password='AdminStrong2026!')
        resp = self.client.get(reverse('exam_export_excel'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('spreadsheetml', resp['Content-Type'])


class RoleAndSecurityTests(BaseSetup):
    def test_role_access_independent_of_name(self):
        self.r_admin.name = 'Суперадмин'
        self.r_admin.save()
        user = User.objects.get(username='admin')
        self.assertTrue(user.is_admin)

    def test_logout_requires_post(self):
        self.client.login(username='stud', password='StudStrong2026!')
        resp = self.client.get(reverse('logout'))
        self.assertEqual(resp.status_code, 405)

    def test_soft_delete_keeps_history(self):
        lesson = self.make_lesson(days_offset=2)
        e = services.create_enrollment_safe(self.st1, lesson, self.admin)
        self.client.login(username='admin', password='AdminStrong2026!')
        self.client.post(reverse('enrollment_delete', args=[e.id]))
        e.refresh_from_db()
        self.assertIsNotNone(e.deleted_at)
        self.assertTrue(EnrollmentHistory.objects.filter(enrollment=e).exists())

    def test_block_user(self):
        self.client.login(username='admin', password='AdminStrong2026!')
        self.client.post(reverse('users'), {
            'action': 'toggle', 'user_id': self.u_stud.id,
        })
        self.u_stud.refresh_from_db()
        self.assertFalse(self.u_stud.is_active)

    def test_login_rate_limit(self):
        for _ in range(5):
            self.client.post(reverse('login'), {'username': 'stud', 'password': 'wrong'})
        resp = self.client.post(reverse('login'), {'username': 'stud', 'password': 'StudStrong2026!'})
        self.assertContains(resp, 'Слишком много попыток')