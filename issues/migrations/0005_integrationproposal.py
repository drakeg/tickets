from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("issues", "0004_integrationcredential"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="integrationcredential",
            name="can_propose",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="IntegrationProposal",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("external_ref", models.CharField(max_length=128)),
                ("action", models.CharField(choices=[("close", "Close"), ("reopen", "Reopen")], max_length=8)),
                ("rationale", models.TextField(max_length=2000)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")], default="pending", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("credential", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="issues.integrationcredential")),
                ("issue", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="integration_proposals", to="issues.issue")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_integration_proposals", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-created_at", "-pk")},
        ),
        migrations.AddConstraint(
            model_name="integrationproposal",
            constraint=models.UniqueConstraint(fields=("credential", "external_ref"), name="unique_integration_external_ref"),
        ),
    ]
