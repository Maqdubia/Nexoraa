from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status


class DeleteMyAccountView(APIView):
    """Delete the authenticated user's own Nexora account."""
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        user = request.user

        if user.is_superuser:
            return Response(
                {"detail": "Administrator accounts cannot be deleted here."},
                status=status.HTTP_403_FORBIDDEN,
            )

        files_to_delete = []

        profile = getattr(user, "profile", None)
        if profile and profile.profile_picture:
            files_to_delete.append(
                (profile.profile_picture.storage, profile.profile_picture.name)
            )

        for resume in user.resumes.all():
            if resume.resume_file:
                files_to_delete.append(
                    (resume.resume_file.storage, resume.resume_file.name)
                )

        if user.groups.filter(name="HR").exists():
            for job in user.recruiter_jobs.all():
                if job.applications.exists():
                    job.created_by = None
                    job.is_published = False
                    job.is_archived = True
                    job.save(update_fields=[
                        "created_by", "is_published",
                        "is_archived", "updated_at"
                    ])
                else:
                    job.delete()

        with transaction.atomic():
            user.delete()

            def remove_uploaded_files():
                for storage, name in files_to_delete:
                    try:
                        storage.delete(name)
                    except Exception:
                        pass

            transaction.on_commit(remove_uploaded_files)

        return Response(status=status.HTTP_204_NO_CONTENT)
