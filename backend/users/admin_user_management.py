from django.contrib.auth.models import User
from django.db.models import Sum
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from billing.models import SubscriptionPayment


def _is_nexora_admin(user):
    return bool(user and user.is_authenticated and user.is_superuser)


def _user_role(user):
    if user.is_superuser:
        return "admin"
    if any(group.name == "HR" for group in user.groups.all()):
        return "recruiter"
    return "student"


class AdminUserListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_nexora_admin(request.user):
            return Response(
                {"detail": "Administrator access is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        users = (
            User.objects.exclude(is_superuser=True)
            .select_related("profile")
            .prefetch_related("groups")
            .order_by("id")
        )

        results = []
        for user in users:
            profile = getattr(user, "profile", None)
            results.append({
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "full_name": profile.full_name if profile else "",
                "company": profile.company if profile else "",
                "role": _user_role(user),
                "is_active": user.is_active,
                "date_joined": user.date_joined,
            })

        return Response(results, status=status.HTTP_200_OK)


class AdminUserDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, user_id):
        if not _is_nexora_admin(request.user):
            return Response(
                {"detail": "Administrator access is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response(
                {"detail": "Account not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if user.is_superuser or user.pk == request.user.pk:
            return Response(
                {"detail": "Administrator accounts cannot be deleted here."},
                status=status.HTTP_403_FORBIDDEN,
            )

        deleted_email = user.email
        user.delete()

        return Response(
            {
                "detail": "Account permanently deleted.",
                "email": deleted_email,
            },
            status=status.HTTP_200_OK,
        )


class AdminPaymentListView(APIView):
    """Read-only payment ledger for Nexora administrators."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_nexora_admin(request.user):
            return Response(
                {"detail": "Administrator access is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        payments = (
            SubscriptionPayment.objects.select_related(
                "subscription",
                "subscription__user",
                "subscription__user__profile",
            )
            .prefetch_related("subscription__user__groups")
            .order_by("-created_at")
        )

        try:
            limit = int(request.query_params.get("limit", 200))
        except (TypeError, ValueError):
            limit = 200
        limit = max(1, min(limit, 500))

        captured_payments = payments.filter(status__iexact="captured")
        summary = {
            "total_payments": payments.count(),
            "captured_payments": captured_payments.count(),
            "failed_payments": payments.filter(status__iexact="failed").count(),
            "captured_amount_paise": (
                captured_payments.aggregate(total=Sum("amount"))["total"] or 0
            ),
        }

        results = []
        for payment in payments[:limit]:
            subscription = payment.subscription
            user = subscription.user
            profile = getattr(user, "profile", None)

            results.append({
                "id": payment.id,
                "payment_id": payment.razorpay_payment_id,
                "invoice_id": payment.invoice_id,
                "customer": {
                    "id": user.id,
                    "email": user.email,
                    "username": user.username,
                    "full_name": profile.full_name if profile else "",
                    "company": profile.company if profile else "",
                    "role": _user_role(user),
                },
                "plan": subscription.plan,
                "target_role": subscription.target_role,
                "billing_cycle": subscription.billing_cycle,
                "amount_paise": payment.amount,
                "currency": payment.currency,
                "method": payment.method,
                "status": payment.status,
                "created_at": payment.created_at,
            })

        return Response(
            {
                "summary": summary,
                "payments": results,
                "returned": len(results),
                "limit": limit,
            },
            status=status.HTTP_200_OK,
        )
