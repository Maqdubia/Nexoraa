"""Role-aware activity timeline for Nexora students and recruiters.

Uses existing records only. No new model or migration is required.
"""

from django.core.exceptions import ObjectDoesNotExist
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from interviews.models import Interview
from jobs.models import ApplicationStatusHistory, Job, JobApplication
from resumes.models import Resume

from .models import SkillGap


MAX_ITEMS_PER_SOURCE = 100
MAX_EVENTS = 150


def _display_name(user):
    try:
        profile = user.profile
    except ObjectDoesNotExist:
        profile = None

    full_name = (getattr(profile, "full_name", "") or "").strip()
    return full_name or user.get_full_name().strip() or user.username or "User"


def _add_event(events, *, event_id, event_type, category, title,
               description, occurred_at, link="", status_value="", metadata=None):
    if not occurred_at:
        return

    try:
        sort_value = occurred_at.timestamp()
        display_time = occurred_at.isoformat()
    except (AttributeError, OSError, OverflowError, ValueError):
        return

    events.append({
        "id": f"{event_type}:{event_id}",
        "type": event_type,
        "category": category,
        "title": title,
        "description": description,
        "occurred_at": display_time,
        "link": link,
        "status": status_value,
        "metadata": metadata or {},
        "_sort": sort_value,
    })


def _student_events(user):
    events = []

    for resume in Resume.objects.filter(user=user).order_by("-uploaded_at")[:MAX_ITEMS_PER_SOURCE]:
        _add_event(
            events,
            event_id=resume.pk,
            event_type="resume_uploaded",
            category="resumes",
            title="Resume uploaded",
            description=f'You uploaded "{resume.title or "My Resume"}".',
            occurred_at=resume.uploaded_at,
            link="/resume",
            metadata={"resume_id": resume.pk, "resume_title": resume.title or "My Resume"},
        )

    applications = (
        JobApplication.objects.filter(user=user)
        .select_related("job")
        .order_by("-applied_at")[:MAX_ITEMS_PER_SOURCE]
    )
    for application in applications:
        job = application.job
        _add_event(
            events,
            event_id=application.pk,
            event_type="application_submitted",
            category="applications",
            title="Job application submitted",
            description=f"You applied for {job.title} at {job.company}.",
            occurred_at=application.applied_at,
            link="/my-applications",
            status_value=application.status,
            metadata={"application_id": application.pk, "job_id": job.pk, "job_title": job.title, "company": job.company},
        )

    histories = (
        ApplicationStatusHistory.objects.filter(application__user=user)
        .select_related("application__job", "changed_by")
        .order_by("-changed_at")[:MAX_ITEMS_PER_SOURCE]
    )
    for item in histories:
        job = item.application.job
        previous = item.previous_status or "Submitted"
        _add_event(
            events,
            event_id=item.pk,
            event_type="application_status_changed",
            category="applications",
            title="Application status updated",
            description=f"Your application for {job.title} at {job.company} changed from {previous} to {item.new_status}.",
            occurred_at=item.changed_at,
            link="/my-applications",
            status_value=item.new_status,
            metadata={"application_id": item.application_id, "job_id": job.pk, "note": item.note or ""},
        )

    interviews = Interview.objects.filter(user=user).order_by("-created_at")[:MAX_ITEMS_PER_SOURCE]
    for interview in interviews:
        if interview.completed_at:
            _add_event(
                events,
                event_id=f"{interview.pk}-completed",
                event_type="interview_completed",
                category="interviews",
                title="AI interview completed",
                description=f"You completed your {interview.interview_type} interview and received a score of {interview.total_score}.",
                occurred_at=interview.completed_at,
                link="/interview-history",
                metadata={"interview_id": interview.pk, "interview_type": interview.interview_type, "score": interview.total_score},
            )
        else:
            _add_event(
                events,
                event_id=f"{interview.pk}-started",
                event_type="interview_started",
                category="interviews",
                title="AI interview started",
                description=f"You started a {interview.interview_type} practice interview.",
                occurred_at=interview.created_at,
                link="/interview-history",
                metadata={"interview_id": interview.pk, "interview_type": interview.interview_type},
            )

    skill_gaps = SkillGap.objects.filter(user=user).select_related("resume").order_by("-created_at")[:MAX_ITEMS_PER_SOURCE]
    for item in skill_gaps:
        _add_event(
            events,
            event_id=item.pk,
            event_type="skill_gap_created",
            category="skills",
            title="Skill-gap analysis created",
            description=f"Your skill match score was {item.match_percentage:.0f}%.",
            occurred_at=item.created_at,
            link="/skill-gap",
            metadata={"skill_gap_id": item.pk, "resume_id": item.resume_id},
        )

    return events


def _recruiter_events(user):
    events = []

    jobs = Job.objects.filter(created_by=user).order_by("-created_at")[:MAX_ITEMS_PER_SOURCE]
    for job in jobs:
        _add_event(
            events,
            event_id=job.pk,
            event_type="job_posted",
            category="jobs",
            title="Job posted",
            description=f"You posted {job.title} at {job.company}.",
            occurred_at=job.created_at,
            link="/hr/jobs",
            status_value="Published" if job.is_published and not job.is_archived else "Hidden",
            metadata={"job_id": job.pk, "job_title": job.title, "company": job.company},
        )

    applications = (
        JobApplication.objects.filter(job__created_by=user)
        .select_related("job", "user", "user__profile")
        .order_by("-applied_at")[:MAX_ITEMS_PER_SOURCE]
    )
    for application in applications:
        candidate = _display_name(application.user)
        job = application.job
        _add_event(
            events,
            event_id=application.pk,
            event_type="candidate_applied",
            category="applications",
            title="New candidate application",
            description=f"{candidate} applied for {job.title} at {job.company}.",
            occurred_at=application.applied_at,
            link=f"/hr/candidates?application={application.pk}",
            status_value=application.status,
            metadata={"application_id": application.pk, "job_id": job.pk, "candidate": candidate},
        )

    histories = (
        ApplicationStatusHistory.objects.filter(application__job__created_by=user)
        .select_related("application__job", "application__user", "application__user__profile", "changed_by")
        .order_by("-changed_at")[:MAX_ITEMS_PER_SOURCE]
    )
    for item in histories:
        application = item.application
        candidate = _display_name(application.user)
        job = application.job
        previous = item.previous_status or "Submitted"
        _add_event(
            events,
            event_id=item.pk,
            event_type="candidate_status_changed",
            category="hiring",
            title="Candidate status updated",
            description=f"{candidate}'s application for {job.title} changed from {previous} to {item.new_status}.",
            occurred_at=item.changed_at,
            link=f"/hr/candidates?application={application.pk}",
            status_value=item.new_status,
            metadata={"application_id": application.pk, "job_id": job.pk, "candidate": candidate, "note": item.note or ""},
        )

    return events


class ActivityHistoryView(APIView):
    """Return the authenticated user's own student or recruiter activity."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        is_recruiter = user.groups.filter(name="HR").exists()

        if user.is_superuser and not is_recruiter:
            return Response(
                {"detail": "Activity history is available in student and recruiter workspaces."},
                status=403,
            )

        role = "recruiter" if is_recruiter else "student"
        events = _recruiter_events(user) if is_recruiter else _student_events(user)
        events.sort(key=lambda item: item["_sort"], reverse=True)

        for event in events:
            event.pop("_sort", None)

        events = events[:MAX_EVENTS]
        return Response({"role": role, "total": len(events), "events": events})
