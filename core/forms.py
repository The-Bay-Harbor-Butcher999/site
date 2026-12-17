from datetime import time
from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from .models import Role, Group, Student, Instructor, Car, Lesson, User


class UserCreateForm(forms.Form):
    username = forms.CharField(label='Логин', max_length=150)
    password = forms.CharField(label='Пароль', widget=forms.PasswordInput, required=True)
    role = forms.ModelChoiceField(queryset=Role.objects.all(), label='Роль', required=True)
    student = forms.ModelChoiceField(
        queryset=Student.objects.filter(user__isnull=True),
        label='Ученик (свободные)', required=False
    )
    instructor = forms.ModelChoiceField(
        queryset=Instructor.objects.filter(user__isnull=True),
        label='Инструктор (свободные)', required=False
    )

    def clean_username(self):
        username = (self.cleaned_data.get('username') or '').strip()
        if not username:
            raise ValidationError('Логин не может быть пустым.')
        if User.objects.filter(username=username).exists():
            raise ValidationError('Пользователь с таким логином уже существует.')
        return username

    def clean_password(self):
        pwd = self.cleaned_data.get('password') or ''
        if not pwd:
            raise ValidationError('Пароль не может быть пустым.')
        temp_user = User(username=self.cleaned_data.get('username', ''))
        validate_password(pwd, user=temp_user)
        return pwd

    def clean(self):
        data = super().clean()
        role = data.get('role')
        if role:
            code = role.code or {
                'Администратор': 'admin',
                'Инструктор': 'instructor',
                'Ученик': 'student',
            }.get(role.name)
            if code == Role.CODE_STUDENT:
                if not data.get('student'):
                    self.add_error('student', 'Для роли «Ученик» выберите ученика.')
                elif User.objects.filter(student=data['student']).exists():
                    self.add_error('student', 'Этот ученик уже привязан к другой учётной записи.')
            if code == Role.CODE_INSTRUCTOR:
                if not data.get('instructor'):
                    self.add_error('instructor', 'Для роли «Инструктор» выберите инструктора.')
                elif User.objects.filter(instructor=data['instructor']).exists():
                    self.add_error('instructor', 'Этот инструктор уже привязан к другой учётной записи.')
        return data

class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ['number', 'program', 'start_date', 'end_date', 'status',
                  'practice_hours_norm', 'theory_hours_norm']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def clean_number(self):
        num = (self.cleaned_data.get('number') or '').strip()
        qs = Group.objects.filter(number=num)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('Группа с таким номером уже существует.')
        return num

    def clean(self):
        data = super().clean()
        s, e = data.get('start_date'), data.get('end_date')
        if s and e and e < s:
            self.add_error('end_date', 'Дата окончания не может быть раньше даты начала.')
        return data


class InstructorForm(forms.ModelForm):
    class Meta:
        model = Instructor
        fields = ['full_name', 'specialization', 'car']


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ['full_name', 'phone', 'group', 'status']


class CarForm(forms.ModelForm):
    class Meta:
        model = Car
        fields = ['plate_number', 'brand', 'transmission', 'status']


class LessonForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = ['lesson_date', 'lesson_time', 'type', 'instructor', 'group',
                  'car', 'place', 'duration_hours']
        widgets = {
            'lesson_date': forms.DateInput(attrs={'type': 'date'}),
            'lesson_time': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        data = super().clean()
        typ = data.get('type')
        car = data.get('car')
        if typ == 'Практика':
            if not car:
                self.add_error('car', 'Для практического занятия выберите автомобиль.')
            elif car.status == 'В ремонте':
                self.add_error('car', 'Автомобиль в ремонте — выбрать нельзя.')
        return data


WEEKDAY_CHOICES = [
    (0, 'Пн'), (1, 'Вт'), (2, 'Ср'), (3, 'Чт'),
    (4, 'Пт'), (5, 'Сб'), (6, 'Вс'),
]


class BatchSlotsForm(forms.Form):
    instructor = forms.ModelChoiceField(queryset=Instructor.objects.all(), label='Инструктор')
    car = forms.ModelChoiceField(queryset=Car.objects.filter(status='Исправен'), label='Автомобиль')
    group = forms.ModelChoiceField(queryset=Group.objects.all(), label='Группа')
    weekdays = forms.MultipleChoiceField(
        choices=WEEKDAY_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        label='Дни недели',
    )
    times = forms.CharField(
        label='Время начала (через запятую, ЧЧ:ММ)',
        initial='10:00, 12:00',
    )
    date_from = forms.DateField(label='С', widget=forms.DateInput(attrs={'type': 'date'}))
    date_to = forms.DateField(label='По', widget=forms.DateInput(attrs={'type': 'date'}))
    place = forms.CharField(label='Место', initial='Автодром', max_length=150)
    duration_hours = forms.DecimalField(
        label='Длительность (ч)', initial=2, min_value=0.5, max_value=12
    )

    def clean_times(self):
        raw = self.cleaned_data.get('times', '')
        parts = [p.strip() for p in raw.replace(';', ',').split(',') if p.strip()]
        if not parts:
            raise ValidationError('Укажите хотя бы одно время.')
        result = []
        for p in parts:
            try:
                hh, mm = p.split(':')
                result.append(time(int(hh), int(mm)))
            except Exception:
                raise ValidationError(f'Неверный формат времени: «{p}». Используйте ЧЧ:ММ.')
        return result

    def clean(self):
        data = super().clean()
        df, dt = data.get('date_from'), data.get('date_to')
        if df and dt and dt < df:
            self.add_error('date_to', 'Дата окончания не может быть раньше даты начала.')
        car = data.get('car')
        if car and car.status == 'В ремонте':
            self.add_error('car', 'Автомобиль в ремонте.')
        return data