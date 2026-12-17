from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError


class Role(models.Model):
    CODE_ADMIN = 'admin'
    CODE_INSTRUCTOR = 'instructor'
    CODE_STUDENT = 'student'
    CODE_CHOICES = [
        (CODE_ADMIN, 'Администратор'),
        (CODE_INSTRUCTOR, 'Инструктор'),
        (CODE_STUDENT, 'Ученик'),
    ]

    name = models.CharField('Название', max_length=50, unique=True)
    code = models.CharField(
        'Код роли', max_length=20, choices=CODE_CHOICES,
        unique=True, null=True, blank=True
    )
    description = models.CharField('Описание', max_length=255, blank=True)

    class Meta:
        db_table = 'roles'
        verbose_name = 'Роль'
        verbose_name_plural = 'Роли'

    def save(self, *args, **kwargs):
        if not self.code:
            mapping = {
                'Администратор': self.CODE_ADMIN,
                'Инструктор': self.CODE_INSTRUCTOR,
                'Ученик': self.CODE_STUDENT,
            }
            self.code = mapping.get(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Group(models.Model):
    STATUS_CHOICES = [
        ('Набор', 'Набор'),
        ('Обучение', 'Обучение'),
        ('Выпуск', 'Выпуск'),
    ]
    number = models.CharField('Номер группы', max_length=20, unique=True)
    program = models.CharField('Программа обучения', max_length=100)
    start_date = models.DateField('Дата начала')
    end_date = models.DateField('Дата окончания')
    status = models.CharField('Статус', max_length=20, choices=STATUS_CHOICES, default='Обучение')
    practice_hours_norm = models.PositiveIntegerField('Норматив практики (ч)', default=56)
    theory_hours_norm = models.PositiveIntegerField('Норматив теории (ч)', default=0)

    class Meta:
        db_table = 'groups'
        verbose_name = 'Группа'
        verbose_name_plural = 'Группы'

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'Дата окончания не может быть раньше даты начала.'})

    def __str__(self):
        return f"Группа №{self.number} ({self.program})"


class Car(models.Model):
    TRANSMISSION_CHOICES = [
        ('МКПП', 'Механическая (МКПП)'),
        ('АКПП', 'Автоматическая (АКПП)'),
    ]
    STATUS_CHOICES = [
        ('Исправен', 'Исправен'),
        ('В ремонте', 'В ремонте'),
    ]
    plate_number = models.CharField('Госномер', max_length=20, unique=True)
    brand = models.CharField('Марка', max_length=100)
    transmission = models.CharField(
        'Коробка передач', max_length=10, choices=TRANSMISSION_CHOICES, default='МКПП'
    )
    status = models.CharField(
        'Состояние', max_length=20, choices=STATUS_CHOICES, default='Исправен'
    )

    class Meta:
        db_table = 'cars'
        verbose_name = 'Автомобиль'
        verbose_name_plural = 'Автомобили'

    def __str__(self):
        return f"{self.brand} ({self.plate_number})"


class Student(models.Model):
    STATUS_CHOICES = [
        ('Активен', 'Активен'),
        ('Академ', 'Академ'),
        ('Отчислен', 'Отчислен'),
        ('Выпущен', 'Выпущен'),
    ]
    full_name = models.CharField('ФИО', max_length=150)
    phone = models.CharField('Телефон', max_length=20)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='students', verbose_name='Группа')
    status = models.CharField('Статус', max_length=20, choices=STATUS_CHOICES, default='Активен')

    class Meta:
        db_table = 'students'
        verbose_name = 'Ученик'
        verbose_name_plural = 'Ученики'

    def __str__(self):
        return f"{self.full_name} (гр. {self.group.number})"


class Instructor(models.Model):
    full_name = models.CharField('ФИО', max_length=150)
    specialization = models.CharField('Специализация', max_length=100)
    car = models.CharField('Автомобиль (примечание)', max_length=100, blank=True)

    class Meta:
        db_table = 'instructors'
        verbose_name = 'Инструктор'
        verbose_name_plural = 'Инструкторы'

    def __str__(self):
        return f"{self.full_name} ({self.specialization})"


class User(AbstractUser):
    role = models.ForeignKey(Role, on_delete=models.PROTECT, null=True, blank=True, verbose_name='Роль')
    student = models.OneToOneField(Student, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Ученик')
    instructor = models.OneToOneField(Instructor, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Инструктор')

    class Meta:
        db_table = 'users'
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    @property
    def role_code(self):
        if self.is_superuser and not self.role:
            return Role.CODE_ADMIN
        if self.role:
            if self.role.code:
                return self.role.code
            return {
                'Администратор': Role.CODE_ADMIN,
                'Инструктор': Role.CODE_INSTRUCTOR,
                'Ученик': Role.CODE_STUDENT,
            }.get(self.role.name)
        return None

    @property
    def is_admin(self):
        return bool(self.is_superuser or self.role_code == Role.CODE_ADMIN)

    @property
    def is_instructor(self):
        return self.role_code == Role.CODE_INSTRUCTOR

    @property
    def is_student(self):
        return self.role_code == Role.CODE_STUDENT

    @property
    def role_name(self):
        if self.is_superuser and not self.role:
            return 'Администратор'
        return self.role.name if self.role else 'Без роли'

    def display_name(self):
        if self.student:
            return self.student.full_name
        if self.instructor:
            return self.instructor.full_name
        return self.username


class Lesson(models.Model):
    TYPE_CHOICES = [
        ('Теория', 'Теория'),
        ('Практика', 'Практика'),
    ]
    lesson_date = models.DateField('Дата занятия', db_index=True)
    lesson_time = models.TimeField('Время занятия')
    type = models.CharField('Тип занятия', max_length=20, choices=TYPE_CHOICES)
    instructor = models.ForeignKey(Instructor, on_delete=models.CASCADE, related_name='lessons', verbose_name='Инструктор')
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='lessons', verbose_name='Группа')
    car = models.ForeignKey(Car, on_delete=models.SET_NULL, null=True, blank=True, related_name='lessons', verbose_name='Автомобиль')
    place = models.CharField('Место проведения', max_length=150)
    duration_hours = models.DecimalField('Длительность (ч)', max_digits=4, decimal_places=1, default=2)

    class Meta:
        db_table = 'lessons'
        verbose_name = 'Занятие'
        verbose_name_plural = 'Занятия'
        indexes = [
            models.Index(fields=['lesson_date', 'instructor'], name='idx_lesson_date_instr'),
        ]

    def clean(self):
        if self.duration_hours is not None and self.duration_hours <= 0:
            raise ValidationError({'duration_hours': 'Длительность должна быть больше нуля.'})
        if self.type == 'Практика':
            if not self.car:
                raise ValidationError({'car': 'Для практического занятия выберите автомобиль.'})
            if self.car.status == 'В ремонте':
                raise ValidationError({'car': 'Автомобиль в ремонте — выбрать нельзя.'})

    def __str__(self):
        return f"{self.lesson_date.strftime('%d.%m.%Y')} {self.lesson_time.strftime('%H:%M')} ({self.type}, {self.instructor.full_name})"


class Enrollment(models.Model):
    STATUS_CREATED = 'Создана'
    STATUS_CONFIRMED = 'Подтверждена'
    STATUS_COMPLETED = 'Проведена'
    STATUS_CANCELLED = 'Отменена'
    STATUS_NO_SHOW = 'Неявка'

    STATUS_CHOICES = [
        (STATUS_CREATED, 'Создана'),
        (STATUS_CONFIRMED, 'Подтверждена'),
        (STATUS_COMPLETED, 'Проведена'),
        (STATUS_CANCELLED, 'Отменена'),
        (STATUS_NO_SHOW, 'Неявка'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments', verbose_name='Ученик')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='enrollments', verbose_name='Занятие')
    status = models.CharField('Статус', max_length=20, choices=STATUS_CHOICES, default=STATUS_CREATED, db_index=True)
    comment = models.TextField('Примечание', blank=True)
    grade = models.PositiveSmallIntegerField(
        'Оценка', null=True, blank=True,
        choices=[(2, '2'), (3, '3'), (4, '4'), (5, '5')]
    )
    is_practice = models.BooleanField('Практическое занятие', default=False, db_index=True)
    deleted_at = models.DateTimeField('Удалена', null=True, blank=True)
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)

    class Meta:
        db_table = 'enrollments'
        verbose_name = 'Запись на занятие'
        verbose_name_plural = 'Записи на занятия'
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'lesson'],
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(status='Отменена'),
                name='uniq_active_student_lesson'
            ),
            models.UniqueConstraint(
                fields=['lesson'],
                condition=models.Q(is_practice=True, deleted_at__isnull=True) & ~models.Q(status='Отменена'),
                name='uniq_one_student_per_practice'
            ),
        ]
        indexes = [
            models.Index(fields=['status', 'created_at'], name='idx_enroll_status_date'),
        ]

    def save(self, *args, **kwargs):
        if self.lesson_id:
            self.is_practice = (self.lesson.type == 'Практика')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Запись №{self.id}: {self.student.full_name} -> {self.lesson}"

class EnrollmentHistory(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='history', verbose_name='Запись')
    old_status = models.CharField('Прежний статус', max_length=20, blank=True)
    new_status = models.CharField('Новый статус', max_length=20)
    changed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name='Кем изменено')
    changed_at = models.DateTimeField('Время изменения', auto_now_add=True)

    class Meta:
        db_table = 'enrollment_history'
        ordering = ['changed_at']


class EnrollmentComment(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='comments', verbose_name='Запись')
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name='Автор')
    text = models.TextField('Текст комментария')
    created_at = models.DateTimeField('Время добавления', auto_now_add=True)

    class Meta:
        db_table = 'enrollment_comments'
        ordering = ['created_at']