from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('schools', '0009_alter_school_logo'),
    ]

    operations = [
        migrations.AddField(
            model_name='academicyear',
            name='jhs_last_term',
            field=models.CharField(
                choices=[
                    ('first_term', 'First Term'),
                    ('second_term', 'Second Term'),
                    ('third_term', 'Third Term'),
                ],
                default='third_term',
                help_text=(
                    'Last term for the school’s final Junior High class. '
                    'Opening the following term graduates that class.'
                ),
                max_length=15,
            ),
        ),
    ]
