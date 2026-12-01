from django.db import migrations


def _canonical(phone: str) -> str | None:
    phone = (phone or '').strip()
    if len(phone) == 13 and phone.startswith('+233') and phone[4:].isdigit():
        return phone
    if len(phone) == 10 and phone.startswith('0') and phone[1:].isdigit():
        return f'+233{phone[1:]}'
    return None


def normalize_phones(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    SchoolAdminInvite = apps.get_model('platform_admin', 'SchoolAdminInvite')

    for invite in SchoolAdminInvite.objects.all().iterator():
        phone = _canonical(invite.phone_number)
        if phone and phone != invite.phone_number:
            invite.phone_number = phone
            invite.save(update_fields=['phone_number'])

    for user in User.objects.all().iterator():
        phone = _canonical(user.phone_number)
        if not phone or phone == user.phone_number:
            continue
        if User.objects.filter(phone_number=phone).exclude(pk=user.pk).exists():
            continue
        user.phone_number = phone
        user.save(update_fields=['phone_number'])


class Migration(migrations.Migration):

    dependencies = [
        ('platform_admin', '0007_link_day_validators'),
        ('accounts', '0005_alter_profile_profile_picture'),
    ]

    operations = [
        migrations.RunPython(normalize_phones, migrations.RunPython.noop),
    ]
