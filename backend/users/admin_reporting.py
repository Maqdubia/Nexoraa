"""Admin-only analytics and report exports for Nexora.

This module intentionally uses the application's existing models and adds no
new database tables or migrations.
"""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile
from xml.sax.saxutils import escape

from django.contrib.auth.models import User
from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from billing.models import SubscriptionPayment
from interviews.models import Interview
from jobs.models import Job, JobApplication
from resumes.models import Resume


def _is_admin(user):
    return bool(user and user.is_authenticated and user.is_superuser)


def _month_bounds(year: int, month: int):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime(year, month, 1), tz)
    if month == 12:
        end = timezone.make_aware(datetime(year + 1, 1, 1), tz)
    else:
        end = timezone.make_aware(datetime(year, month + 1, 1), tz)
    return start, end


def _six_month_buckets():
    now = timezone.localtime()
    buckets = []
    for offset in range(5, -1, -1):
        month_index = now.month - offset
        year = now.year
        while month_index <= 0:
            month_index += 12
            year -= 1
        start, end = _month_bounds(year, month_index)
        buckets.append({
            "key": f"{year}-{month_index:02d}",
            "label": start.strftime("%b %Y"),
            "year": year,
            "month": month_index,
            "registrations": User.objects.filter(
                is_superuser=False,
                date_joined__gte=start,
                date_joined__lt=end,
            ).count(),
            "resumes": Resume.objects.filter(
                uploaded_at__gte=start,
                uploaded_at__lt=end,
            ).count(),
            "applications": JobApplication.objects.filter(
                applied_at__gte=start,
                applied_at__lt=end,
            ).count(),
            "completed_interviews": Interview.objects.filter(
                completed_at__isnull=False,
                completed_at__gte=start,
                completed_at__lt=end,
            ).count(),
            "revenue_paise": SubscriptionPayment.objects.filter(
                status__iexact="captured",
                created_at__gte=start,
                created_at__lt=end,
            ).aggregate(total=Sum("amount"))["total"] or 0,
        })
    return buckets


def _analytics_payload():
    now = timezone.localtime()
    current_start, current_end = _month_bounds(now.year, now.month)
    previous_month = now.month - 1 or 12
    previous_year = now.year if now.month > 1 else now.year - 1
    previous_start, previous_end = _month_bounds(previous_year, previous_month)

    customer_users = User.objects.filter(is_superuser=False).distinct()
    recruiter_users = customer_users.filter(groups__name="HR").distinct()
    student_users = customer_users.exclude(groups__name="HR").distinct()

    total_accounts = customer_users.count()
    active_accounts = customer_users.filter(is_active=True).count()
    inactive_accounts = total_accounts - active_accounts

    current_registrations = customer_users.filter(
        date_joined__gte=current_start,
        date_joined__lt=current_end,
    ).count()
    previous_registrations = customer_users.filter(
        date_joined__gte=previous_start,
        date_joined__lt=previous_end,
    ).count()
    if previous_registrations:
        registration_growth = round(
            ((current_registrations - previous_registrations) / previous_registrations) * 100,
            1,
        )
    else:
        registration_growth = 100.0 if current_registrations else 0.0

    captured = SubscriptionPayment.objects.filter(status__iexact="captured")
    payment_status_counts = {
        "total": SubscriptionPayment.objects.count(),
        "captured": captured.count(),
        "failed": SubscriptionPayment.objects.filter(status__iexact="failed").count(),
    }
    payment_status_counts["other"] = max(
        0,
        payment_status_counts["total"]
        - payment_status_counts["captured"]
        - payment_status_counts["failed"],
    )

    captured_total = captured.aggregate(total=Sum("amount"))["total"] or 0
    current_revenue = captured.filter(
        created_at__gte=current_start,
        created_at__lt=current_end,
    ).aggregate(total=Sum("amount"))["total"] or 0
    previous_revenue = captured.filter(
        created_at__gte=previous_start,
        created_at__lt=previous_end,
    ).aggregate(total=Sum("amount"))["total"] or 0
    if previous_revenue:
        revenue_growth = round(((current_revenue - previous_revenue) / previous_revenue) * 100, 1)
    else:
        revenue_growth = 100.0 if current_revenue else 0.0

    total_interviews = Interview.objects.count()
    completed_interviews = Interview.objects.filter(completed_at__isnull=False).count()

    return {
        "generated_at": now.isoformat(),
        "accounts": {
            "total": total_accounts,
            "students": student_users.count(),
            "recruiters": recruiter_users.count(),
            "active": active_accounts,
            "inactive": inactive_accounts,
            "new_this_month": current_registrations,
            "new_previous_month": previous_registrations,
            "growth_percent": registration_growth,
        },
        "content": {
            "total_resumes": Resume.objects.count(),
            "total_jobs": Job.objects.count(),
            "published_jobs": Job.objects.filter(is_published=True, is_archived=False).count(),
            "total_applications": JobApplication.objects.count(),
            "total_interviews": total_interviews,
            "completed_interviews": completed_interviews,
            "interviews_completed_this_month": Interview.objects.filter(
                completed_at__gte=current_start,
                completed_at__lt=current_end,
            ).count(),
        },
        "revenue": {
            "captured_amount_paise": captured_total,
            "captured_amount_inr": round(captured_total / 100, 2),
            "current_month_paise": current_revenue,
            "previous_month_paise": previous_revenue,
            "growth_percent": revenue_growth,
        },
        "payments": payment_status_counts,
        "monthly_trends": _six_month_buckets(),
    }


class AdminAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin(request.user):
            return Response(
                {"detail": "Administrator access is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(_analytics_payload(), status=status.HTTP_200_OK)


def _report_sheets():
    """Return a list of (sheet title, rows) for the XLSX exporter."""
    analytics = _analytics_payload()
    accounts = User.objects.filter(is_superuser=False).select_related("profile").prefetch_related("groups").order_by("id")
    resumes = Resume.objects.select_related("user").order_by("-uploaded_at")
    jobs = Job.objects.select_related("created_by").order_by("-created_at")
    applications = JobApplication.objects.select_related("user", "job").order_by("-applied_at")
    interviews = Interview.objects.select_related("user").order_by("-created_at")
    payments = SubscriptionPayment.objects.select_related("subscription", "subscription__user").order_by("-created_at")

    overview_rows = [["Metric", "Value"]]
    overview_rows.extend([
        ["Generated at", analytics["generated_at"]],
        ["Total accounts (excluding admins)", analytics["accounts"]["total"]],
        ["Students", analytics["accounts"]["students"]],
        ["Recruiters", analytics["accounts"]["recruiters"]],
        ["Active accounts", analytics["accounts"]["active"]],
        ["Inactive accounts", analytics["accounts"]["inactive"]],
        ["New registrations this month", analytics["accounts"]["new_this_month"]],
        ["Registration growth (%)", analytics["accounts"]["growth_percent"]],
        ["Resumes uploaded", analytics["content"]["total_resumes"]],
        ["Total jobs", analytics["content"]["total_jobs"]],
        ["Published jobs", analytics["content"]["published_jobs"]],
        ["Job applications", analytics["content"]["total_applications"]],
        ["Total interviews", analytics["content"]["total_interviews"]],
        ["Completed interviews", analytics["content"]["completed_interviews"]],
        ["Captured revenue (INR)", analytics["revenue"]["captured_amount_inr"]],
        ["Captured payments", analytics["payments"]["captured"]],
        ["Failed payments", analytics["payments"]["failed"]],
    ])

    account_rows = [["User ID", "Username", "Email", "Full name", "Company", "Role", "Active", "Joined"]]
    for user in accounts:
        profile = getattr(user, "profile", None)
        role = "recruiter" if user.groups.filter(name="HR").exists() else "student"
        account_rows.append([
            user.id, user.username, user.email,
            profile.full_name if profile else "",
            profile.company if profile else "",
            role, "Yes" if user.is_active else "No", user.date_joined.isoformat(),
        ])

    resume_rows = [["Resume ID", "User", "Email", "Title", "Score", "Uploaded"]]
    for resume in resumes:
        resume_rows.append([
            resume.id, resume.user.username, resume.user.email,
            resume.title, resume.resume_score if resume.resume_score is not None else "",
            resume.uploaded_at.isoformat(),
        ])

    job_rows = [["Job ID", "Title", "Company", "Location", "Source", "Published", "Archived", "Created"]]
    for job in jobs:
        job_rows.append([
            job.id, job.title, job.company, job.location, job.source,
            "Yes" if job.is_published else "No",
            "Yes" if job.is_archived else "No",
            job.created_at.isoformat(),
        ])

    application_rows = [["Application ID", "Student", "Email", "Job", "Company", "Status", "Applied"]]
    for app in applications:
        application_rows.append([
            app.id, app.user.username, app.user.email, app.job.title,
            app.job.company, app.status, app.applied_at.isoformat(),
        ])

    interview_rows = [["Interview ID", "User", "Email", "Type", "Score", "Completed", "Created"]]
    for interview in interviews:
        interview_rows.append([
            interview.id, interview.user.username, interview.user.email,
            interview.interview_type, interview.total_score,
            interview.completed_at.isoformat() if interview.completed_at else "No",
            interview.created_at.isoformat(),
        ])

    payment_rows = [["Payment ID", "Customer", "Email", "Plan", "Target role", "Amount (paise)", "Currency", "Method", "Status", "Created"]]
    for payment in payments:
        subscription = payment.subscription
        customer = subscription.user
        payment_rows.append([
            payment.razorpay_payment_id, customer.username, customer.email,
            subscription.plan, subscription.target_role, payment.amount,
            payment.currency, payment.method, payment.status,
            payment.created_at.isoformat(),
        ])

    trend_rows = [["Month", "Registrations", "Resumes", "Applications", "Completed interviews", "Captured revenue (paise)"]]
    for item in analytics["monthly_trends"]:
        trend_rows.append([
            item["label"], item["registrations"], item["resumes"],
            item["applications"], item["completed_interviews"], item["revenue_paise"],
        ])

    return [
        ("Overview", overview_rows),
        ("Accounts", account_rows),
        ("Resumes", resume_rows),
        ("Jobs", job_rows),
        ("Applications", application_rows),
        ("Interviews", interview_rows),
        ("Payments", payment_rows),
        ("Monthly Trends", trend_rows),
    ]


def _column_name(number):
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _cell_xml(value, row_number, column_number):
    ref = f"{_column_name(column_number)}{row_number}"
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    text = "" if value is None else str(value)
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(text)}</t></is></c>'


def _build_xlsx(sheets):
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        content_overrides = []
        relationships = []
        workbook_sheets = []
        for index, (title, rows) in enumerate(sheets, start=1):
            sheet_id = f"rId{index}"
            safe_title = title[:31]
            workbook_sheets.append(
                f'<sheet name="{escape(safe_title)}" sheetId="{index}" r:id="{sheet_id}"/>'
            )
            relationships.append(
                f'<Relationship Id="{sheet_id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{index}.xml"/>'
            )
            content_overrides.append(
                f'<Override PartName="/xl/worksheets/sheet{index}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            row_xml = []
            for row_number, row in enumerate(rows, start=1):
                cells = "".join(_cell_xml(value, row_number, col) for col, value in enumerate(row, start=1))
                row_xml.append(f'<row r="{row_number}">{cells}</row>')
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<sheetData>' + "".join(row_xml) + '</sheetData></worksheet>'
            )
            archive.writestr(f"xl/worksheets/sheet{index}.xml", sheet_xml)

        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + "".join(content_overrides) + '</Types>'
        )
        root_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        )
        workbook = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>' + "".join(workbook_sheets) + '</sheets></workbook>'
        )
        workbook_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(relationships) + '</Relationships>'
        )
        styles = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            '</styleSheet>'
        )
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/styles.xml", styles)
    return output.getvalue()


def _pdf_escape(value):
    text = str(value).encode("latin-1", "replace").decode("latin-1")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf(lines):
    wrapped = []
    for line in lines:
        line = str(line)
        while len(line) > 92:
            wrapped.append(line[:92])
            line = "  " + line[92:]
        wrapped.append(line)
    pages = [wrapped[i:i + 54] for i in range(0, len(wrapped), 54)] or [[]]

    objects = []
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    page_ids = [5 + index * 2 for index in range(len(pages))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

    for index, page_lines in enumerate(pages):
        content_id = 4 + index * 2
        page_id = 5 + index * 2
        commands = ["BT", "/F1 9 Tf", "48 794 Td", "12 TL"]
        for line in page_lines:
            commands.append(f"({_pdf_escape(line)}) Tj")
            commands.append("T*")
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1", "replace")
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream + b"\nendstream"
        )
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        )

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(obj if isinstance(obj, bytes) else obj.encode("latin-1", "replace"))
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode("ascii")
    )
    return bytes(output)


def _pdf_lines():
    analytics = _analytics_payload()
    lines = [
        "NEXORA - ADMINISTRATION REPORT",
        f"Generated: {analytics['generated_at']}",
        "",
        "PLATFORM ACCOUNTS",
        f"Total accounts (excluding admins): {analytics['accounts']['total']}",
        f"Students: {analytics['accounts']['students']}",
        f"Recruiters: {analytics['accounts']['recruiters']}",
        f"Active: {analytics['accounts']['active']} | Inactive: {analytics['accounts']['inactive']}",
        f"New this month: {analytics['accounts']['new_this_month']} | Growth: {analytics['accounts']['growth_percent']}%",
        "",
        "PLATFORM ACTIVITY",
        f"Resumes uploaded: {analytics['content']['total_resumes']}",
        f"Jobs: {analytics['content']['total_jobs']} | Published: {analytics['content']['published_jobs']}",
        f"Job applications: {analytics['content']['total_applications']}",
        f"Interviews: {analytics['content']['total_interviews']} | Completed: {analytics['content']['completed_interviews']}",
        "",
        "PAYMENTS AND REVENUE",
        f"Captured revenue (INR): {analytics['revenue']['captured_amount_inr']:.2f}",
        f"Captured: {analytics['payments']['captured']} | Failed: {analytics['payments']['failed']} | Other/pending: {analytics['payments']['other']}",
        f"Revenue growth this month: {analytics['revenue']['growth_percent']}%",
        "",
        "SIX-MONTH TREND",
        "Month | Registrations | Resumes | Applications | Completed interviews | Revenue (INR)",
    ]
    for item in analytics["monthly_trends"]:
        lines.append(
            f"{item['label']} | {item['registrations']} | {item['resumes']} | "
            f"{item['applications']} | {item['completed_interviews']} | {item['revenue_paise'] / 100:.2f}"
        )
    lines.extend(["", "ACCOUNT REGISTER (non-admin accounts)"])
    for user in User.objects.filter(is_superuser=False).prefetch_related("groups").order_by("id"):
        role = "Recruiter" if user.groups.filter(name="HR").exists() else "Student"
        lines.append(f"#{user.id} {user.username} | {user.email} | {role} | {'Active' if user.is_active else 'Inactive'}")
    lines.extend(["", "RESUME REGISTER"])
    for resume in Resume.objects.select_related("user").order_by("-uploaded_at"):
        score = "" if resume.resume_score is None else resume.resume_score
        lines.append(f"#{resume.id} {resume.title} | {resume.user.email} | Score: {score} | {resume.uploaded_at:%Y-%m-%d}")
    lines.extend(["", "JOB REGISTER"])
    for job in Job.objects.order_by("-created_at"):
        lines.append(f"#{job.id} {job.title} | {job.company} | {job.location} | {'Published' if job.is_published else 'Unpublished'}")
    lines.extend(["", "APPLICATION REGISTER"])
    for app in JobApplication.objects.select_related("user", "job").order_by("-applied_at"):
        lines.append(f"#{app.id} {app.user.email} | {app.job.title} - {app.job.company} | {app.status} | {app.applied_at:%Y-%m-%d}")
    lines.extend(["", "INTERVIEW REGISTER"])
    for interview in Interview.objects.select_related("user").order_by("-created_at"):
        completed = interview.completed_at.strftime("%Y-%m-%d") if interview.completed_at else "In progress"
        lines.append(f"#{interview.id} {interview.user.email} | {interview.interview_type} | Score: {interview.total_score} | {completed}")
    lines.extend(["", "PAYMENT REGISTER"])
    for payment in SubscriptionPayment.objects.select_related("subscription", "subscription__user").order_by("-created_at"):
        lines.append(
            f"{payment.razorpay_payment_id} | {payment.subscription.user.email} | "
            f"{payment.amount / 100:.2f} {payment.currency} | {payment.status} | {payment.created_at:%Y-%m-%d}"
        )
    return lines


class AdminExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin(request.user):
            return Response(
                {"detail": "Administrator access is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        export_format = str(request.query_params.get("file_format", "xlsx")).lower()
        if export_format == "xlsx":
            content = _build_xlsx(_report_sheets())
            response = HttpResponse(
                content,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            response["Content-Disposition"] = 'attachment; filename="nexora-admin-report.xlsx"'
            return response
        if export_format == "pdf":
            content = _build_pdf(_pdf_lines())
            response = HttpResponse(content, content_type="application/pdf")
            response["Content-Disposition"] = 'attachment; filename="nexora-admin-report.pdf"'
            return response

        return Response(
            {"detail": "Unsupported export format. Use file_format=xlsx or file_format=pdf."},
            status=status.HTTP_400_BAD_REQUEST,
        )
