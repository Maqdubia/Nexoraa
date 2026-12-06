from django.db import migrations, models


STATUS_CHOICES = [
    ("Applied", "Applied"),
    ("Shortlisted", "Shortlisted"),
    ("Under Interview", "Under Interview"),
    ("Rejected", "Rejected"),
    ("Selected", "Selected"),
]


class Migration(migrations.Migration):

    dependencies = [
        ("jobs", "0005_phase_one_job_application_foundation"),
    ]

    operations = [
        migrations.AlterField(
            model_name="jobapplication",
            name="status",
            field=models.CharField(
                max_length=20,
                choices=STATUS_CHOICES,
                default="Applied",
            ),
        ),
        migrations.AlterField(
            model_name="applicationstatushistory",
            name="previous_status",
            field=models.CharField(
                max_length=20,
                choices=STATUS_CHOICES,
                blank=True,
                default="",
            ),
        ),
        migrations.AlterField(
            model_name="applicationstatushistory",
            name="new_status",
            field=models.CharField(
                max_length=20,
                choices=STATUS_CHOICES,
            ),
        ),
    ]