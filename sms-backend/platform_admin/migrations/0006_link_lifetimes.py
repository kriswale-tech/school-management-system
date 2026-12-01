from django.db import migrations, models


def seed_link_days(apps, schema_editor):
    """Copy the environment lifetimes onto the existing settings row, in days."""
    import os

    PlatformSettings = apps.get_model('platform_admin', 'PlatformSettings')
    row = PlatformSettings.objects.order_by('created_at').first()
    if row is None:
        return

    def days(name, default):
        raw = (os.getenv(name) or '').strip()
        if not raw:
            return default
        try:
            seconds = int(raw)
        except ValueError:
            return default
        if seconds <= 0:
            return default
        rounded = round(seconds / 86400) or 1
        return max(1, min(365, rounded))

    row.receipt_link_days = days('RECEIPT_LINK_MAX_AGE_SECONDS', 30)
    row.report_link_days = days('REPORT_LINK_MAX_AGE_SECONDS', 30)
    row.fee_schedule_link_days = days('FEE_SCHEDULE_LINK_MAX_AGE_SECONDS', 90)
    row.save(
        update_fields=[
            'receipt_link_days',
            'report_link_days',
            'fee_schedule_link_days',
            'updated_at',
        ]
    )


class Migration(migrations.Migration):

    dependencies = [
        ('platform_admin', '0005_channel_policy'),
    ]

    operations = [
        migrations.AddField(
            model_name='platformsettings',
            name='receipt_link_days',
            field=models.PositiveIntegerField(
                default=30,
                help_text='How many days a new receipt link stays valid.',
            ),
        ),
        migrations.AddField(
            model_name='platformsettings',
            name='report_link_days',
            field=models.PositiveIntegerField(
                default=30,
                help_text='How many days a new report link stays valid.',
            ),
        ),
        migrations.AddField(
            model_name='platformsettings',
            name='fee_schedule_link_days',
            field=models.PositiveIntegerField(
                default=90,
                help_text='How many days a new fee-schedule link stays valid.',
            ),
        ),
        migrations.RunPython(seed_link_days, migrations.RunPython.noop),
    ]
