from django.contrib import admin
from .models import (
    Role, Group, Student, Instructor, User, Car, Lesson,
    Enrollment, EnrollmentHistory, EnrollmentComment
)

admin.site.register([
    Role, Group, Student, Instructor, User, Car, Lesson,
    Enrollment, EnrollmentHistory, EnrollmentComment,
])