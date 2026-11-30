from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('migration', '0006_historical_finance'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='migrationfile',
            name='retention_until',
        ),
    ]
