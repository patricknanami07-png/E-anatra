import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("courses", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(name="Group", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("slug", models.SlugField(max_length=140, unique=True)),
            ("description", models.TextField(blank=True)),
            ("visibility", models.CharField(choices=[("PUBLIC", "Public (lisible par tous)"), ("MEMBERS", "Réservé aux membres du groupe")], default="PUBLIC", max_length=10)),
            ("who_can_post", models.CharField(choices=[("MEMBERS", "Tous les membres"), ("STAFF", "Équipe pédagogique uniquement (annonces)")], default="MEMBERS", max_length=10)),
            ("is_active", models.BooleanField(default=True)),
            ("order", models.PositiveSmallIntegerField(default=0)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("school", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="groups", to="courses.school")),
        ], options={"ordering": ["order", "name"]}),
        migrations.CreateModel(name="Membership", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("joined_at", models.DateTimeField(auto_now_add=True)),
            ("group", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="memberships", to="community.group")),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="group_memberships", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="MemberProfile", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("show_full_name", models.BooleanField(default=False)),
            ("show_bio", models.BooleanField(default=True)),
            ("show_stats", models.BooleanField(default=True)),
            ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="community_profile", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Post", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("body", models.TextField()),
            ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ("edited_at", models.DateTimeField(blank=True, null=True)),
            ("is_hidden", models.BooleanField(default=False)),
            ("hidden_reason", models.CharField(blank=True, max_length=12)),
            ("deleted_at", models.DateTimeField(blank=True, null=True)),
            ("delete_reason", models.TextField(blank=True)),
            ("author", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("deleted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("title", models.CharField(blank=True, max_length=200)),
            ("is_pinned", models.BooleanField(default=False)),
            ("pinned_at", models.DateTimeField(blank=True, null=True)),
            ("is_locked", models.BooleanField(default=False)),
            ("group", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="posts", to="community.group")),
        ], options={"ordering": ["-is_pinned", "-created_at", "-id"], "abstract": False}),
        migrations.CreateModel(name="Comment", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("body", models.TextField()),
            ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ("edited_at", models.DateTimeField(blank=True, null=True)),
            ("is_hidden", models.BooleanField(default=False)),
            ("hidden_reason", models.CharField(blank=True, max_length=12)),
            ("deleted_at", models.DateTimeField(blank=True, null=True)),
            ("delete_reason", models.TextField(blank=True)),
            ("author", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("deleted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("parent", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="replies", to="community.comment")),
            ("post", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="comments", to="community.post")),
        ], options={"ordering": ["created_at", "id"], "abstract": False}),
        migrations.CreateModel(name="Reaction", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("kind", models.CharField(choices=[("LIKE", "J'aime"), ("LOVE", "J'adore"), ("HELPFUL", "Utile"), ("THANKS", "Merci")], max_length=10)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("comment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reactions", to="community.comment")),
            ("post", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reactions", to="community.post")),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reactions", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="Report", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("reason", models.CharField(choices=[("SPAM", "Spam"), ("INSULTS", "Insultes"), ("HARASSMENT", "Harcèlement"), ("FORBIDDEN_CONTENT", "Contenu interdit"), ("IMPERSONATION", "Usurpation d'identité"), ("FRAUD", "Fraude / arnaque"), ("OTHER", "Autre")], max_length=20)),
            ("details", models.TextField(blank=True)),
            ("status", models.CharField(choices=[("OPEN", "À traiter"), ("ACTION_TAKEN", "Mesure prise"), ("DISMISSED", "Sans suite")], db_index=True, default="OPEN", max_length=15)),
            ("handled_at", models.DateTimeField(blank=True, null=True)),
            ("resolution_note", models.TextField(blank=True)),
            ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ("comment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reports", to="community.comment")),
            ("handled_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
            ("post", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reports", to="community.post")),
            ("reporter", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reports_made", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["-created_at", "-id"]}),
        migrations.AddConstraint(model_name="membership", constraint=models.UniqueConstraint(fields=("user", "group"), name="uniq_group_membership")),
        migrations.AddConstraint(model_name="reaction", constraint=models.CheckConstraint(
            condition=models.Q(models.Q(("post__isnull", False), ("comment__isnull", True)), models.Q(("post__isnull", True), ("comment__isnull", False)), _connector="OR"),
            name="reaction_post_xor_comment")),
        migrations.AddConstraint(model_name="reaction", constraint=models.UniqueConstraint(
            condition=models.Q(("post__isnull", False)), fields=("user", "post"), name="uniq_reaction_per_post")),
        migrations.AddConstraint(model_name="reaction", constraint=models.UniqueConstraint(
            condition=models.Q(("comment__isnull", False)), fields=("user", "comment"), name="uniq_reaction_per_comment")),
        migrations.AddConstraint(model_name="report", constraint=models.CheckConstraint(
            condition=models.Q(models.Q(("post__isnull", False), ("comment__isnull", True)), models.Q(("post__isnull", True), ("comment__isnull", False)), _connector="OR"),
            name="report_post_xor_comment")),
        migrations.AddConstraint(model_name="report", constraint=models.UniqueConstraint(
            condition=models.Q(("status", "OPEN"), ("post__isnull", False)), fields=("reporter", "post"), name="uniq_open_report_per_post")),
        migrations.AddConstraint(model_name="report", constraint=models.UniqueConstraint(
            condition=models.Q(("status", "OPEN"), ("comment__isnull", False)), fields=("reporter", "comment"), name="uniq_open_report_per_comment")),
    ]
