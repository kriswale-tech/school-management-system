import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('schools', '0010_academicyear_jhs_last_term'),
        ('platform_admin', '0004_phase3_comms'),
    ]

    operations = [
        migrations.AddField(
            model_name='platformsettings',
            name='login_sms_enabled',
            field=models.BooleanField(
                default=True,
                help_text='All-schools default: send login codes by SMS when SMS is available.',
            ),
        ),
        migrations.AddField(
            model_name='platformsettings',
            name='login_email_enabled',
            field=models.BooleanField(
                default=True,
                help_text='All-schools default: send login codes by email when email is available.',
            ),
        ),
        migrations.AddField(
            model_name='platformsettings',
            name='staff_notify_sms_enabled',
            field=models.BooleanField(
                default=False,
                help_text='All-schools default: text staff the in-app notice when SMS is available.',
            ),
        ),
        migrations.AddField(
            model_name='platformsettings',
            name='staff_notify_email_enabled',
            field=models.BooleanField(
                default=True,
                help_text='All-schools default: email staff the in-app notice when email is available.',
            ),
        ),
        migrations.CreateModel(
            name='SchoolChannelPolicy',
            fields=[
                (
                    'id',
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('login_sms_enabled', models.BooleanField(blank=True, null=True)),
                ('login_email_enabled', models.BooleanField(blank=True, null=True)),
                ('staff_notify_sms_enabled', models.BooleanField(blank=True, null=True)),
                ('staff_notify_email_enabled', models.BooleanField(blank=True, null=True)),
                (
                    'school',
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='channel_policy',
                        to='schools.school',
                    ),
                ),
            ],
            options={
                'verbose_name': 'School channel policy',
            },
        ),
    ]
