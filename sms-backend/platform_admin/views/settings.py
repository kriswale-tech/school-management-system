from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from platform_admin.authentication import PlatformJWTCookieAuthentication
from platform_admin.models import PlatformUser
from platform_admin.permissions import IsPlatformAuthenticated
from platform_admin.models import SchoolChannelPolicy
from platform_admin.serializers import (
    PlatformSettingsSerializer,
    SchoolChannelPolicyResponseSerializer,
    SchoolChannelPolicySerializer,
)
from platform_admin.services.audit import record_audit
from platform_admin.services.settings import get_platform_settings, update_platform_settings
from platform_admin.utils import client_ip
from schools.models import School


class PlatformSettingsView(APIView):
    authentication_classes = [PlatformJWTCookieAuthentication]
    permission_classes = [IsPlatformAuthenticated]

    @extend_schema(responses={200: PlatformSettingsSerializer})
    def get(self, request):
        return Response(PlatformSettingsSerializer(get_platform_settings()).data)

    @extend_schema(
        request=PlatformSettingsSerializer,
        responses={200: PlatformSettingsSerializer},
    )
    def patch(self, request):
        if request.platform_user.role != PlatformUser.Role.SUPER_ADMIN:
            return Response(
                {'detail': 'Only super admins can update platform settings.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = PlatformSettingsSerializer(
            get_platform_settings(),
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        updated = update_platform_settings(**serializer.validated_data)
        record_audit(
            actor=request.platform_user,
            action='platform.settings.updated',
            target_type='platform_settings',
            target_id=str(updated.pk),
            detail=serializer.validated_data,
            ip_address=client_ip(request),
        )
        return Response(PlatformSettingsSerializer(updated).data)


def school_channel_payload(school: School) -> dict:
    from django.conf import settings as django_settings

    from notifications.services.channel_policy import (
        effective_login_channels,
        effective_staff_channels,
    )

    policy = SchoolChannelPolicy.objects.filter(school=school).first()

    def stored(name):
        if policy is None:
            return None
        return getattr(policy, name)

    return {
        'school_id': school.id,
        'school_name': school.name,
        'sms_enabled': bool(django_settings.SMS_ENABLED),
        'email_enabled': bool(django_settings.EMAIL_ENABLED),
        'login_sms_enabled': stored('login_sms_enabled'),
        'login_email_enabled': stored('login_email_enabled'),
        'staff_notify_sms_enabled': stored('staff_notify_sms_enabled'),
        'staff_notify_email_enabled': stored('staff_notify_email_enabled'),
        'effective_login_channels': sorted(effective_login_channels(school)),
        'effective_staff_channels': sorted(effective_staff_channels(school)),
    }


class SchoolChannelPolicyView(APIView):
    authentication_classes = [PlatformJWTCookieAuthentication]
    permission_classes = [IsPlatformAuthenticated]

    def _school(self, pk) -> School:
        school = School.objects.filter(pk=pk).first()
        if school is None:
            from rest_framework.exceptions import NotFound

            raise NotFound('School not found.')
        return school

    @extend_schema(responses={200: SchoolChannelPolicyResponseSerializer})
    def get(self, request, pk):
        return Response(school_channel_payload(self._school(pk)))

    @extend_schema(
        request=SchoolChannelPolicySerializer,
        responses={200: SchoolChannelPolicyResponseSerializer},
    )
    def patch(self, request, pk):
        if request.platform_user.role != PlatformUser.Role.SUPER_ADMIN:
            return Response(
                {'detail': 'Only super admins can update platform settings.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        school = self._school(pk)
        serializer = SchoolChannelPolicySerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        policy, _created = SchoolChannelPolicy.objects.get_or_create(school=school)
        for key, value in serializer.validated_data.items():
            setattr(policy, key, value)
        policy.save()
        record_audit(
            actor=request.platform_user,
            action='platform.settings.updated',
            target_type='school_channel_policy',
            target_id=str(school.pk),
            detail={'school_id': str(school.pk), **serializer.validated_data},
            ip_address=client_ip(request),
        )
        return Response(school_channel_payload(school))
