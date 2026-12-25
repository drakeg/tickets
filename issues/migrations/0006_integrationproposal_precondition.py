from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("issues", "0005_integrationproposal")]

    operations = [
        migrations.AddField(
            model_name="integrationproposal",
            name="expected_issue_open",
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="integrationproposal",
            name="expected_change_id",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="integrationproposal",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"), ("approved", "Approved"),
                    ("rejected", "Rejected"), ("stale", "Stale"),
                ],
                default="pending", max_length=12,
            ),
        ),
    ]
