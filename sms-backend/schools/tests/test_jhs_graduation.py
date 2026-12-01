from datetime import date, timedelta
from decimal import Decimal

from django.db.models import F
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from academics.models import ClassLevel, Level
from accounts.tests.factories import create_user, set_client_auth_cookies, user_school
from fees.models import FeeItem, FeeStructure, StudentFee
from fees.services.desk import list_fee_desk_rows
from schools.services.academic_calendar import _unreleased_report_count
from schools.tests.test_term_transition import _add_year, _named_stream, _school_fee
from students.models import ClassEnrollment
from students.tests.factories import create_student, enroll_student


def _jhs_classes(school):
    level = Level.objects.create(
        school=school,
        name='Junior High',
        order=1,
        is_system_generated=False,
    )
    jhs2 = ClassLevel.objects.create(
        school=school,
        level=level,
        name='JHS 2',
        order=1,
        is_system_generated=False,
    )
    jhs3 = ClassLevel.objects.create(
        school=school,
        level=level,
        name='JHS 3',
        order=2,
        is_system_generated=False,
    )
    return jhs2, jhs3


class JhsGraduationTests(APITestCase):
    def setUp(self):
        self.admin = create_user(is_active=True, email='jhs-grad-admin@test.com')
        set_client_auth_cookies(self.client, self.admin)
        self.school = user_school(self.admin)

    def test_calendar_offers_last_term_only_for_a_jhs_final_class(self):
        today = date.today()
        year, _terms = _add_year(self.school, '2026/2027', today - timedelta(days=10))
        _jhs_classes(self.school)

        calendar = self.client.get(reverse('school-academic-year-list'))
        self.assertEqual(calendar.status_code, status.HTTP_200_OK)
        self.assertEqual(calendar.data['jhs_leaving_class']['name'], 'JHS 3')
        self.assertEqual(calendar.data['years'][0]['jhs_last_term'], 'third_term')

        updated = self.client.patch(
            reverse('school-academic-year-jhs-last-term', args=[year.id]),
            {'jhs_last_term': 'second_term'},
            format='json',
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK, updated.data)
        year.refresh_from_db()
        self.assertEqual(year.jhs_last_term, 'second_term')

    def test_primary_school_cannot_set_a_jhs_last_term(self):
        today = date.today()
        year, _terms = _add_year(self.school, '2026/2027', today - timedelta(days=10))
        level = Level.objects.create(
            school=self.school,
            name='Primary',
            is_system_generated=False,
        )
        ClassLevel.objects.create(
            school=self.school,
            level=level,
            name='Primary 6',
            is_system_generated=False,
        )

        response = self.client.patch(
            reverse('school-academic-year-jhs-last-term', args=[year.id]),
            {'jhs_last_term': 'second_term'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        year.refresh_from_db()
        self.assertEqual(year.jhs_last_term, 'third_term')

    def test_opening_the_term_after_the_last_term_graduates_jhs_3(self):
        today = date.today()
        year, terms = _add_year(
            self.school,
            '2026/2027',
            today - timedelta(days=80),
            active_term='second_term',
        )
        year.jhs_last_term = 'second_term'
        year.save(update_fields=['jhs_last_term', 'updated_at'])
        jhs2, jhs3 = _jhs_classes(self.school)
        continuing = _named_stream(jhs2, 'A')
        leaving = _named_stream(jhs3, 'A')
        younger = create_student(school=self.school, student_id='J2-1', first_name='Kojo')
        leaver = create_student(school=self.school, student_id='J3-1', first_name='Ama')
        repeater = create_student(school=self.school, student_id='J3-2', first_name='Yaw')
        enroll_student(student=younger, term=terms['second_term'], stream=continuing)
        enroll_student(student=leaver, term=terms['second_term'], stream=leaving)
        enroll_student(student=repeater, term=terms['second_term'], stream=leaving)
        _school_fee(self.school, terms['second_term'], self.admin)

        preview = self.client.get(reverse('school-transition-preview'))
        self.assertEqual(preview.status_code, status.HTTP_200_OK, preview.data)
        by_class = {row['source_class_name']: row for row in preview.data['placements']}
        self.assertEqual(by_class['JHS 2']['outcome'], 'stay')
        self.assertEqual(by_class['JHS 3']['outcome'], 'graduate')
        self.assertEqual(by_class['JHS 3']['graduate_reason'], 'jhs_last_term')
        self.assertEqual(preview.data['graduate_count'], 2)

        response = self.client.post(
            reverse('school-transition-confirm'),
            {
                'acknowledge_warnings': True,
                'keep_student_ids': [str(repeater.id)],
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        leaver.refresh_from_db()
        repeater.refresh_from_db()
        younger.refresh_from_db()
        self.assertTrue(leaver.is_graduated)
        self.assertFalse(repeater.is_graduated)
        self.assertFalse(younger.is_graduated)
        self.assertFalse(leaver.enrollments.filter(term=terms['third_term']).exists())
        self.assertTrue(ClassEnrollment.objects.filter(
            student=leaver,
            term=terms['second_term'],
        ).exists())
        self.assertTrue(repeater.enrollments.filter(term=terms['third_term'], stream=leaving).exists())
        self.assertTrue(younger.enrollments.filter(term=terms['third_term'], stream=continuing).exists())
        self.assertFalse(StudentFee.objects.filter(student=leaver, term=terms['third_term']).exists())
        self.assertTrue(StudentFee.objects.filter(student=repeater, term=terms['third_term']).exists())
        self.assertTrue(StudentFee.objects.filter(student=younger, term=terms['third_term']).exists())

    def test_third_term_default_keeps_jhs_3_enrolled(self):
        today = date.today()
        _year, terms = _add_year(
            self.school,
            '2026/2027',
            today - timedelta(days=80),
            active_term='second_term',
        )
        _jhs2, jhs3 = _jhs_classes(self.school)
        stream = _named_stream(jhs3, 'A')
        student = create_student(school=self.school, student_id='J3-STAY')
        enroll_student(student=student, term=terms['second_term'], stream=stream)
        _school_fee(self.school, terms['second_term'], self.admin)

        response = self.client.post(
            reverse('school-transition-confirm'),
            {'acknowledge_warnings': True},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        student.refresh_from_db()
        self.assertFalse(student.is_graduated)
        self.assertTrue(student.enrollments.filter(term=terms['third_term']).exists())

    def test_bulk_graduate_keeps_the_roll_and_drops_the_report_warning(self):
        today = date.today()
        year, terms = _add_year(
            self.school,
            '2026/2027',
            today - timedelta(days=80),
            active_term='second_term',
        )
        year.jhs_last_term = 'second_term'
        year.save(update_fields=['jhs_last_term', 'updated_at'])
        _jhs2, jhs3 = _jhs_classes(self.school)
        stream = _named_stream(jhs3, 'A')
        done = create_student(school=self.school, student_id='J3-DONE', first_name='Abena')
        still = create_student(school=self.school, student_id='J3-STILL', first_name='Kwame')
        enroll_student(student=done, term=terms['second_term'], stream=stream)
        enroll_student(student=still, term=terms['second_term'], stream=stream)

        listed = self.client.get(
            reverse('academics-class-students', args=[stream.id]),
        )
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertTrue(listed.data['graduation']['enabled'])
        self.assertEqual(listed.data['graduation']['class_name'], 'JHS 3')

        graduated = self.client.post(
            reverse('academics-class-graduate-students', args=[stream.id]),
            {'student_ids': [str(done.id)]},
            format='json',
        )
        self.assertEqual(graduated.status_code, status.HTTP_200_OK, graduated.data)
        self.assertEqual(graduated.data['graduated_count'], 1)
        self.assertEqual(graduated.data['missing_report_count'], 1)
        done.refresh_from_db()
        self.assertTrue(done.is_graduated)
        self.assertTrue(ClassEnrollment.objects.filter(
            student=done,
            term=terms['second_term'],
        ).exists())
        self.assertEqual(
            _unreleased_report_count(school=self.school, term=terms['second_term']),
            1,
        )

        too_early = year
        too_early.jhs_last_term = 'third_term'
        too_early.save(update_fields=['jhs_last_term', 'updated_at'])
        refused = self.client.post(
            reverse('academics-class-graduate-students', args=[stream.id]),
            {'student_ids': [str(still.id)]},
            format='json',
        )
        self.assertEqual(refused.status_code, status.HTTP_400_BAD_REQUEST)
        still.refresh_from_db()
        self.assertFalse(still.is_graduated)

    def test_graduated_pupil_who_owes_stays_on_the_fee_desk(self):
        today = date.today()
        _year, terms = _add_year(self.school, '2026/2027', today - timedelta(days=10))
        _jhs2, jhs3 = _jhs_classes(self.school)
        stream = _named_stream(jhs3, 'A')
        student = create_student(school=self.school, student_id='J3-OWE')
        enroll_student(student=student, term=terms['first_term'], stream=stream)
        structure = FeeStructure.objects.create(
            school=self.school,
            term=terms['first_term'],
            created_by=self.admin,
        )
        item = FeeItem.objects.create(
            fee_structure=structure,
            name='Tuition',
            amount=Decimal('80.00'),
            applies_to_type=FeeItem.AppliesToType.SCHOOL,
            student_type=FeeItem.StudentType.ALL_STUDENTS,
        )
        StudentFee.objects.create(
            student=student,
            term=terms['first_term'],
            fee_structure=structure,
            fee_item=item,
            name='Tuition',
            amount=Decimal('80.00'),
        )
        student.is_graduated = True
        student.save(update_fields=['is_graduated', 'updated_at'])

        debtor_ids = list(
            list_fee_desk_rows(school=self.school, term=terms['first_term'], all_time=True)
            .filter(total_billed__gt=F('total_paid'))
            .values_list('student_id', flat=True)
        )
        self.assertIn(student.id, debtor_ids)
