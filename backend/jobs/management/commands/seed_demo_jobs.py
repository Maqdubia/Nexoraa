from datetime import date

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from jobs.models import Job


class Command(BaseCommand):
    help = "Create Nexora sample recruiter jobs as unpublished drafts."

    def handle(self, *args, **options):
        User = get_user_model()

        recruiter = User.objects.filter(
            username__iexact="maqdubia"
        ).first()

        if not recruiter:
            self.stdout.write(
                self.style.WARNING(
                    "Recruiter maqdubia not found. No jobs created."
                )
            )
            return

        if not recruiter.groups.filter(name="HR").exists():
            self.stdout.write(
                self.style.WARNING(
                    "maqdubia is not an HR recruiter. No jobs created."
                )
            )
            return

        jobs = [
            {
                "title": "Data Analyst",
                "company": "DataSphere Analytics",
                "location": "Bengaluru, Karnataka",
                "job_type": "Full Time",
                "work_mode": "Hybrid",
                "experience": "Fresher / 0–2 years",
                "salary": "₹9–11 LPA",
                "vacancies": 2,
                "application_deadline": date(2027, 1, 25),
                "required_skills": [
                    "Python", "SQL", "Advanced Excel", "Power BI",
                    "Tableau", "Statistics", "Pandas", "NumPy",
                    "Data Visualization",
                ],
                "description": (
                    "DataSphere Analytics is seeking a Data Analyst "
                    "to transform raw data into meaningful business "
                    "insights, create dashboards, identify trends "
                    "and support data-driven decisions."
                ),
                "responsibilities": (
                    "Collect and clean datasets.\n"
                    "Perform exploratory data analysis.\n"
                    "Write SQL queries.\n"
                    "Develop Power BI or Tableau dashboards.\n"
                    "Identify trends and anomalies.\n"
                    "Prepare reports.\n"
                    "Present findings to stakeholders."
                ),
                "requirements": (
                    "Bachelor's degree in Computer Science, Data Science, "
                    "Statistics or Mathematics.\n"
                    "Knowledge of Python and SQL.\n"
                    "Practical understanding of Pandas and NumPy.\n"
                    "Familiarity with Power BI or Tableau.\n"
                    "Understanding of statistics and visualization."
                ),
                "benefits": (
                    "₹9–11 LPA annual CTC.\n"
                    "Health insurance.\n"
                    "Paid leave.\n"
                    "Training and development.\n"
                    "Mentorship from senior analysts."
                ),
            },
            {
                "title": "Junior Machine Learning Engineer",
                "company": "AetherAI Technologies",
                "location": "Hyderabad, Telangana",
                "job_type": "Full Time",
                "work_mode": "Remote",
                "experience": "Fresher / 0–2 years",
                "salary": "₹11–14 LPA",
                "vacancies": 2,
                "application_deadline": date(2027, 2, 15),
                "required_skills": [
                    "Python", "Machine Learning", "Scikit-learn",
                    "TensorFlow", "PyTorch", "Pandas", "NumPy",
                    "SQL", "NLP", "Statistics",
                ],
                "description": (
                    "AetherAI Technologies is looking for a Junior "
                    "Machine Learning Engineer to develop ML models, "
                    "prepare datasets, evaluate model performance "
                    "and contribute to AI solutions."
                ),
                "responsibilities": (
                    "Prepare and clean datasets.\n"
                    "Develop machine learning models.\n"
                    "Implement classification and regression workflows.\n"
                    "Perform feature engineering.\n"
                    "Evaluate model performance.\n"
                    "Integrate ML models into applications.\n"
                    "Document experiments."
                ),
                "requirements": (
                    "Bachelor's degree in Computer Science, Data Science "
                    "or AI.\n"
                    "Strong Python fundamentals.\n"
                    "Understanding of supervised and unsupervised learning.\n"
                    "Familiarity with Scikit-learn.\n"
                    "Knowledge of statistics, SQL and Git.\n"
                    "Academic ML projects are desirable."
                ),
                "benefits": (
                    "₹11–14 LPA annual CTC.\n"
                    "Remote working.\n"
                    "Health insurance.\n"
                    "Learning budget.\n"
                    "Mentorship.\n"
                    "Career growth opportunities."
                ),
            },
        ]

        created = 0
        skipped = 0

        with transaction.atomic():
            for data in jobs:
                title = data["title"]

                existing = Job.objects.filter(
                    created_by=recruiter,
                    title__iexact=title,
                ).first()

                if existing:
                    self.stdout.write(
                        f"Already exists; left unchanged: {title}"
                    )
                    skipped += 1
                    continue

                Job.objects.create(
                    **data,
                    created_by=recruiter,
                    source="recruiter",
                    is_published=False,
                    is_archived=False,
                )

                self.stdout.write(
                    self.style.SUCCESS(f"Saved draft: {title}")
                )
                created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Finished: {created} created, {skipped} already existed."
            )
        )
