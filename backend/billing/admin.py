
from decimal import Decimal

from django.contrib import admin

from .models import (
    RazorpayPlan,
    Subscription,
    SubscriptionPayment,
    SubscriptionWebhookEvent,
    FeatureUsage,
)


@admin.register(RazorpayPlan)
class RazorpayPlanAdmin(admin.ModelAdmin):
    list_display = (
        "target_role",
        "display_name",
        "plan",
        "billing_cycle",
        "amount",
        "currency",
        "razorpay_plan_id",
        "is_active",
    )

    list_filter = (
        "target_role",
        "plan",
        "billing_cycle",
        "is_active",
    )

    search_fields = (
        "display_name",
        "razorpay_plan_id",
    )

    readonly_fields = ("created_at",)

    ordering = (
        "target_role",
        "plan",
        "billing_cycle",
    )


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "target_role",
        "plan",
        "billing_cycle",
        "amount",
        "currency",
        "status",
        "is_active",
        "current_start",
        "current_end",
        "created_at",
    )

    list_filter = (
        "target_role",
        "plan",
        "billing_cycle",
        "status",
        "currency",
    )

    search_fields = (
        "user__username",
        "user__email",
        "razorpay_subscription_id",
        "razorpay_payment_id",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
        "razorpay_subscription_id",
        "razorpay_payment_id",
        "last_provider_event_at",
        "current_start",
        "current_end",
        "cancelled_at",
    )

    ordering = ("-created_at",)
class SubscriptionStatusFilter(admin.SimpleListFilter):
    title = "subscription status"
    parameter_name = "subscription_status"

    def lookups(self, request, model_admin):
        return Subscription.STATUS_CHOICES

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(subscription__status=self.value())
        return queryset

@admin.register(SubscriptionPayment)
class SubscriptionPaymentAdmin(admin.ModelAdmin):
    list_display = (
        "razorpay_payment_id",
        "customer_name",
        "customer_email",
        "target_role",
        "plan",
        "billing_cycle",
        "payment_amount",
        "method",
        "status",
        "subscription_status",
        "subscription_active",
        "subscription_start",
        "subscription_end",
        "invoice_id",
        "created_at",
    )

    list_filter = (
    "status",
    "currency",
    "method",
    "subscription__target_role",
    "subscription__plan",
    "subscription__billing_cycle",
    SubscriptionStatusFilter,
)

    search_fields = (
        "razorpay_payment_id",
        "invoice_id",
        "subscription__user__username",
        "subscription__user__email",
        "subscription__razorpay_subscription_id",
    )

    date_hierarchy = "created_at"

    ordering = ("-created_at",)

    empty_value_display = "—"

    readonly_fields = (
        "subscription",
        "customer_name",
        "customer_email",
        "target_role",
        "plan",
        "billing_cycle",
        "payment_amount",
        "subscription_status",
        "subscription_active",
        "subscription_start",
        "subscription_end",
        "razorpay_payment_id",
        "invoice_id",
        "amount",
        "currency",
        "method",
        "status",
        "raw_payload",
        "created_at",
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("subscription", "subscription__user")
        )

    @admin.display(
        description="Customer",
        ordering="subscription__user__username",
    )
    def customer_name(self, obj):
        user = obj.subscription.user
        full_name_method = getattr(user, "get_full_name", None)
        full_name = full_name_method().strip() if callable(full_name_method) else ""
        return full_name or getattr(user, "username", str(user))

    @admin.display(
        description="Email",
        ordering="subscription__user__email",
    )
    def customer_email(self, obj):
        return obj.subscription.user.email or "—"

    @admin.display(
        description="Role",
        ordering="subscription__target_role",
    )
    def target_role(self, obj):
        return obj.subscription.get_target_role_display()

    @admin.display(
        description="Package",
        ordering="subscription__plan",
    )
    def plan(self, obj):
        return obj.subscription.get_plan_display()

    @admin.display(
        description="Billing cycle",
        ordering="subscription__billing_cycle",
    )
    def billing_cycle(self, obj):
        return obj.subscription.get_billing_cycle_display()

    @admin.display(
        description="Amount paid",
        ordering="amount",
    )
    def payment_amount(self, obj):
        if obj.currency.upper() == "INR":
            rupees = Decimal(obj.amount) / Decimal("100")
            return f"₹{rupees:,.2f}"

        return f"{obj.currency} {obj.amount:,} (stored minor units)"

    @admin.display(
        description="Subscription status",
        ordering="subscription__status",
    )
    def subscription_status(self, obj):
        return obj.subscription.get_status_display()

    @admin.display(
        description="Subscription active",
        boolean=True,
    )
    def subscription_active(self, obj):
        return obj.subscription.is_active

    @admin.display(
        description="Valid from",
        ordering="subscription__current_start",
    )
    def subscription_start(self, obj):
        return obj.subscription.current_start

    @admin.display(
        description="Valid until",
        ordering="subscription__current_end",
    )
    def subscription_end(self, obj):
        return obj.subscription.current_end

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SubscriptionWebhookEvent)
class SubscriptionWebhookEventAdmin(admin.ModelAdmin):
    list_display = (
        "event_id",
        "event_type",
        "processed",
        "received_at",
        "processed_at",
    )

    list_filter = (
        "event_type",
        "processed",
        "received_at",
    )

    search_fields = (
        "event_id",
        "event_type",
    )

    readonly_fields = (
        "event_id",
        "event_type",
        "payload",
        "processed",
        "received_at",
        "processed_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FeatureUsage)
class FeatureUsageAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "feature",
        "period_start",
        "usage_count",
        "updated_at",
    )

    list_filter = (
        "feature",
        "period_start",
    )

    search_fields = (
        "user__username",
        "user__email",
    )

    readonly_fields = ("updated_at",)

    ordering = ("-period_start",)
