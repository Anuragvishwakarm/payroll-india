from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F


class User(AbstractUser):
    class Role(models.TextChoices):
        COMPANY_ADMIN = 'company_admin', 'Company admin'
        HR = 'hr', 'HR'
        FINANCE = 'finance', 'Finance'
        EMPLOYEE = 'employee', 'Employee'

    # Null only for platform superusers who manage all companies.
    company = models.ForeignKey(
        'organizations.Company', null=True, blank=True,
        on_delete=models.PROTECT, related_name='users',
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.EMPLOYEE)
    # A sign-in token is valid only while its "sv" claim equals this number. Raising it ends every older session.
    session_version = models.PositiveIntegerField(default=0)

    def end_sessions(self):
        """Signs the user out of every device (all tokens issued so far stop working on their next request)."""
        type(self).objects.filter(pk=self.pk).update(session_version=F('session_version') + 1)
        self.refresh_from_db(fields=['session_version'])