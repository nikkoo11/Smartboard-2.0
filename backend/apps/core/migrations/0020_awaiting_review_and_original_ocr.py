from django.db import migrations, models


def backfill_original_extracted_text(apps, schema_editor):
    Capture = apps.get_model('core', 'Capture')
    Capture.objects.filter(original_extracted_text='').exclude(
        extracted_text=''
    ).update(original_extracted_text=models.F('extracted_text'))


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0019_make_student_id_nullable'),
    ]

    operations = [
        migrations.AddField(
            model_name='capture',
            name='original_extracted_text',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.RunPython(
            backfill_original_extracted_text,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='lessonsession',
            name='processing_status',
            field=models.CharField(
                choices=[
                    ('idle', 'Idle'),
                    ('pending', 'Pending'),
                    ('cleaning', 'Cleaning Images'),
                    ('ocr', 'Performing OCR'),
                    ('awaiting_review', 'Awaiting Teacher Review'),
                    ('pdf', 'Generating PDF'),
                    ('email', 'Sending Email'),
                    ('completed', 'Completed'),
                    ('failed', 'Failed'),
                ],
                default='idle',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='processingtask',
            name='stage',
            field=models.CharField(
                choices=[
                    ('queued', 'Queued'),
                    ('cleaning', 'Cleaning Images'),
                    ('ocr', 'Performing OCR'),
                    ('awaiting_review', 'Awaiting Teacher Review'),
                    ('pdf', 'Generating PDF'),
                    ('done', 'Done'),
                    ('failed', 'Failed'),
                ],
                default='queued',
                max_length=20,
            ),
        ),
    ]
