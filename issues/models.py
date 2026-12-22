import datetime
from .middleware import get_current_user
from django.contrib.auth.models import User
from django.db import models
from django.conf import settings

class Priority(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        verbose_name = 'priority'
        verbose_name_plural = 'priorities'

    def __str__(self):
        return self.name

class Issue(models.Model):
    requestor_name = models.CharField(max_length=50, default=get_current_user())
    summary = models.CharField(max_length=50)
    description = models.CharField(max_length=500)
    priority = models.ForeignKey(Priority, on_delete=models.CASCADE)
    pub_date = models.DateTimeField('date_published')
    assigned = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    issue_open = models.BooleanField(default="True")
    def __str__(self):
        return self.requestor_name



class IssueChange(models.Model):
    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name='changes')
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
    )
    actor_name = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)
    before = models.JSONField()
    after = models.JSONField()

    class Meta:
        ordering = ['-created_at', '-pk']


class IntegrationCredential(models.Model):
    """Revocable service credential. Never store its bearer secret in plaintext."""

    name = models.CharField(max_length=100)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        help_text="Dedicated non-superuser account granted issues.view_issue.",
    )
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
