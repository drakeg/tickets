from django.contrib import admin
from django import forms
from django.template.response import TemplateResponse
from django.utils import timezone
import hashlib
import secrets
from django.db import transaction
from django.core.exceptions import PermissionDenied

from .models import Issue, IssueChange, Priority, IntegrationCredential, IntegrationProposal
from .integration_review import review_integration_proposal
from .services import bulk_update_ticket_status, triage_snapshot


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    actions = ('close_selected_tickets', 'reopen_selected_tickets')

    def _change_status(self, request, queryset, is_open):
        if not self.has_change_permission(request):
            raise PermissionDenied
        changed = bulk_update_ticket_status(queryset, is_open, request.user)
        self.message_user(
            request, f'{changed} ticket(s) updated; unchanged tickets skipped.',
        )

    @admin.action(description='Close selected tickets', permissions=['change'])
    def close_selected_tickets(self, request, queryset):
        self._change_status(request, queryset, False)

    @admin.action(description='Reopen selected tickets', permissions=['change'])
    def reopen_selected_tickets(self, request, queryset):
        self._change_status(request, queryset, True)

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        # The admin form has already applied its values to obj. Read the
        # persisted row before saving so the audit records the actual transition.
        before = None
        if change:
            stored = Issue.objects.select_for_update().get(pk=obj.pk)
            before = triage_snapshot(stored)

        super().save_model(request, obj, form, change)

        if before is not None:
            after = triage_snapshot(obj)
            if before != after:
                IssueChange.objects.create(
                    issue=obj,
                    actor=request.user,
                    actor_name=request.user.get_username(),
                    before=before,
                    after=after,
                )


admin.site.register(Priority)


class IntegrationCredentialForm(forms.ModelForm):
    class Meta:
        model = IntegrationCredential
        fields = ("name", "user", "is_active", "can_propose", "expires_at")

    def clean_user(self):
        user = self.cleaned_data["user"]
        if not user.is_active or user.is_superuser or not user.has_perm("issues.view_issue"):
            raise forms.ValidationError(
                "Select an active, non-superuser integration account with issues.view_issue."
            )
        return user

    def clean(self):
        data = super().clean()
        user = data.get("user")
        if user and data.get("can_propose") and not user.has_perm("issues.add_integrationproposal"):
            self.add_error("can_propose", "The account must have issues.add_integrationproposal.")
        return data


@admin.register(IntegrationCredential)
class IntegrationCredentialAdmin(admin.ModelAdmin):
    """Issue a random key once and store only its digest; revoke by deactivation."""

    form = IntegrationCredentialForm
    list_display = ("name", "user", "is_active", "can_propose", "expires_at", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "user__username")
    readonly_fields = ("created_at",)

    def save_model(self, request, obj, form, change):
        if not change:
            secret = "sd1_" + secrets.token_urlsafe(32)
            obj.token_hash = hashlib.sha256(secret.encode("ascii")).hexdigest()
            obj._issued_token = secret
        super().save_model(request, obj, form, change)

    def response_add(self, request, obj, post_url_continue=None):
        token = getattr(obj, "_issued_token", None)
        if token is None:
            return super().response_add(request, obj, post_url_continue)
        # Render directly, not through Django messages/cookies, logs or redirects.
        response = TemplateResponse(request, "admin/issues/integrationcredential/issued.html", {
            **self.admin_site.each_context(request),
            "title": "Integration credential created",
            "credential": obj,
            "secret": token,
            "opts": self.model._meta,
        })
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response


@admin.register(IntegrationProposal)
class IntegrationProposalAdmin(admin.ModelAdmin):
    """Review untrusted proposals; regular form changes cannot enact status."""

    list_display = ("id", "issue", "external_ref", "action", "status", "created_at", "reviewed_by")
    list_filter = ("status", "action")
    search_fields = ("external_ref", "issue__summary")
    readonly_fields = (
        "issue", "credential", "external_ref", "action", "rationale",
        "expected_issue_open", "expected_change_id",
        "status", "created_at", "reviewed_at", "reviewed_by",
    )
    actions = ("approve_selected", "reject_selected")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        raise PermissionDenied("Review proposals using the approval actions.")

    def _decide(self, request, queryset, approve):
        if not request.user.has_perms((
            "issues.view_issue", "issues.change_issue",
            "issues.change_integrationproposal",
        )):
            raise PermissionDenied
        reviewed = 0
        for pk in queryset.order_by("pk").values_list("pk", flat=True):
            if review_integration_proposal(pk, request.user, approve=approve):
                reviewed += 1
        self.message_user(
            request, f"{reviewed} proposal(s) reviewed; other items were already decided or became stale. Refresh the queue."
        )

    @admin.action(description="Approve proposals and apply audited ticket status", permissions=["change"])
    def approve_selected(self, request, queryset):
        self._decide(request, queryset, True)

    @admin.action(description="Reject proposals (no ticket changes)", permissions=["change"])
    def reject_selected(self, request, queryset):
        self._decide(request, queryset, False)
