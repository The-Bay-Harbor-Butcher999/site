import os
import secrets
from datetime import date, time, timedelta
from django.core.management.base import BaseCommand
from core.models import (
    Role, Group, Student, Instructor, Car, User,
    Lesson, Enrollment, EnrollmentHistory, EnrollmentComment
)


class Command(BaseCommand):
    help = 'Наполняет БД тестовыми данными автошколы (VIEW создаётся миграцией 0003)'

    def _get_or_generate_password(self, env_name, username):
        pwd = os.getenv(env_name, '').strip()
        if pwd:
            return pwd, False
        return f"{username}-{secrets.token_urlsafe(8)}", True

    def handle(self, *args, **options):
        if User.objects.exists():
            self.stdout.write('Тестовые данные уже загружены.')
            return

        r_admin = Role.objects.create(name='Администратор', code=Role.CODE_ADMIN,
                                      description='Полный доступ ко всем разделам')
        r_instr = Role.objects.create(name='Инструктор', code=Role.CODE_INSTRUCTOR,
                                      description='Проведение занятий и отметка посещаемости')
        r_stud = Role.objects.create(name='Ученик', code=Role.CODE_STUDENT,
                                     description='Запись на занятия и просмотр расписания')

        today = date.today()
        g101 = Group.objects.create(
            number='101', program='Категория B (МКПП)',
            start_date=today - timedelta(days=30), end_date=today + timedelta(days=60),
            status='Обучение', practice_hours_norm=56, theory_hours_norm=0
        )
        g102 = Group.objects.create(
            number='102', program='Категория B (АКПП)',
            start_date=today - timedelta(days=15), end_date=today + timedelta(days=75),
            status='Обучение', practice_hours_norm=56, theory_hours_norm=0
        )

        car1 = Car.objects.create(plate_number='А123ВС39', brand='Lada Vesta',
                                  transmission='МКПП', status='Исправен')
        car2 = Car.objects.create(plate_number='К456МН39', brand='Hyundai Solaris',
                                  transmission='АКПП', status='Исправен')
        car3 = Car.objects.create(plate_number='М789РТ39', brand='Kia Rio',
                                  transmission='АКПП', status='В ремонте')

        i1 = Instructor.objects.create(full_name='Иванов Иван Иванович',
                                       specialization='Категория B (МКПП)', car='Lada Vesta (А123ВС39)')
        i2 = Instructor.objects.create(full_name='Сидоров Алексей Петрович',
                                       specialization='Категория B (АКПП)', car='Hyundai Solaris (К456МН39)')

        s1 = Student.objects.create(full_name='Петров Пётр Сергеевич',
                                    phone='+7 (900) 111-22-33', group=g101, status='Активен')
        s2 = Student.objects.create(full_name='Смирнов Дмитрий Олегович',
                                    phone='+7 (900) 222-33-44', group=g101, status='Активен')
        s3 = Student.objects.create(full_name='Козлова Анна Викторовна',
                                    phone='+7 (900) 333-44-55', group=g102, status='Активен')
        s4 = Student.objects.create(full_name='Морозов Илья Андреевич',
                                    phone='+7 (900) 444-55-66', group=g102, status='Активен')

        creds = []

        def make_user(username, role, student=None, instructor=None, env_name=''):
            pwd, generated = self._get_or_generate_password(env_name, username)
            u = User(username=username, role=role, student=student, instructor=instructor)
            u.set_password(pwd)
            if role.code == Role.CODE_ADMIN:
                u.is_staff = True
                u.is_superuser = True
            u.save()
            creds.append((username, pwd, role.name, generated))
            return u

        u_admin = make_user('admin', r_admin, env_name='DEMO_ADMIN_PASSWORD')
        u_ivanov = make_user('ivanov', r_instr, instructor=i1, env_name='DEMO_INSTRUCTOR_PASSWORD')
        u_sidorov = make_user('sidorov', r_instr, instructor=i2, env_name='DEMO_INSTRUCTOR_PASSWORD')
        u_petrov = make_user('petrov', r_stud, student=s1, env_name='DEMO_STUDENT_PASSWORD')
        u_smirnov = make_user('smirnov', r_stud, student=s2, env_name='DEMO_STUDENT_PASSWORD')

        lessons = [
            # прошлые
            Lesson.objects.create(lesson_date=today - timedelta(days=5), lesson_time=time(10, 0),
                                  type='Теория', instructor=i1, group=g101, place='Класс ПДД №1',
                                  duration_hours=2),
            Lesson.objects.create(lesson_date=today - timedelta(days=4), lesson_time=time(12, 0),
                                  type='Практика', instructor=i1, group=g101, car=car1,
                                  place='Автодром', duration_hours=2),
            Lesson.objects.create(lesson_date=today - timedelta(days=3), lesson_time=time(14, 0),
                                  type='Практика', instructor=i2, group=g102, car=car2,
                                  place='Город, маршрут №2', duration_hours=2),
            Lesson.objects.create(lesson_date=today - timedelta(days=2), lesson_time=time(16, 0),
                                  type='Теория', instructor=i2, group=g102, place='Класс ПДД №2',
                                  duration_hours=2),
            # сегодня/будущие
            Lesson.objects.create(lesson_date=today, lesson_time=time(23, 30),
                                  type='Практика', instructor=i1, group=g101, car=car1,
                                  place='Автодром', duration_hours=2),
            Lesson.objects.create(lesson_date=today + timedelta(days=2), lesson_time=time(10, 0),
                                  type='Практика', instructor=i1, group=g101, car=car1,
                                  place='Город, маршрут №1', duration_hours=2),
            Lesson.objects.create(lesson_date=today + timedelta(days=3), lesson_time=time(11, 30),
                                  type='Практика', instructor=i2, group=g102, car=car2,
                                  place='Автодром', duration_hours=2),
            Lesson.objects.create(lesson_date=today + timedelta(days=4), lesson_time=time(15, 0),
                                  type='Теория', instructor=i1, group=g101, place='Класс ПДД №1',
                                  duration_hours=2),
        ]

        # ВАЖНО: на практическое занятие — только один активный ученик.
        # На теорию — сколько угодно.
        demo_enrollments = [
            # Теория (прошлая) — несколько учеников
            (s1, lessons[0], 'Проведена', 'Отработаны билеты 1–10', u_ivanov, 5),
            (s2, lessons[0], 'Проведена', 'Присутствовал', u_ivanov, 4),
            # Практика (прошлая) — один ученик
            (s1, lessons[1], 'Проведена', 'Уверенная парковка задним ходом', u_ivanov, 4),
            # Практика (прошлая, другая группа) — один ученик
            (s3, lessons[2], 'Проведена', 'Хорошее управление на перекрёстках', u_sidorov, 5),
            # Теория (прошлая) — несколько учеников, включая неявку
            (s3, lessons[3], 'Неявка', 'Болезнь', u_sidorov, None),
            (s4, lessons[3], 'Проведена', 'Теория сдана', u_sidorov, 5),
            # Практика (сегодня) — один активный ученик
            (s2, lessons[4], 'Создана', 'Занятие сегодня (< 24 ч до начала)', u_petrov, None),
            # Практика (будущая) — один активный ученик
            (s1, lessons[5], 'Создана', 'Хочу отработать разворот', u_petrov, None),
            # Практика (будущая, другая группа) — один активный ученик
            (s4, lessons[6], 'Подтверждена', 'Подтверждено', u_sidorov, None),
            # Теория (будущая) — несколько учеников
            (s1, lessons[7], 'Создана', 'Запись на теорию', u_petrov, None),
            (s2, lessons[7], 'Подтверждена', 'Подтверждено инструктором', u_ivanov, None),
        ]

        for st, les, status, note, actor, grade in demo_enrollments:
            enr = Enrollment.objects.create(student=st, lesson=les, status=status,
                                            comment=note, grade=grade)
            EnrollmentHistory.objects.create(enrollment=enr, old_status='',
                                             new_status='Создана', changed_by=u_admin)
            if status != 'Создана':
                EnrollmentHistory.objects.create(enrollment=enr, old_status='Создана',
                                                 new_status=status, changed_by=actor)
            if note:
                EnrollmentComment.objects.create(enrollment=enr, author=actor, text=note)

        self.stdout.write(self.style.SUCCESS(
            f'Демо-данные загружены: 5 пользователей, {len(demo_enrollments)} записей, 3 автомобиля.'
        ))
        self.stdout.write('')
        self.stdout.write('=== УЧЁТНЫЕ ДАННЫЕ ===')
        for username, pwd, role_name, generated in creds:
            mark = ' (сгенерирован)' if generated else ' (из .env)'
            self.stdout.write(f'  {role_name:15s} | {username:10s} | {pwd}{mark}')
        self.stdout.write('Запишите пароли — в базе они хранятся только в виде хешей.')