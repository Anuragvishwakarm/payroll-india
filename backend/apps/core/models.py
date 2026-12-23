from django.db import models
from django.db.models import Q


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantModel(TimeStampedModel):
    """Every business table inherits this, so every row belongs to one company."""
    company = models.ForeignKey(
        'organizations.Company',
        on_delete=models.PROTECT,
        related_name='%(app_label)s_%(class)s_set',
    )

    class Meta:
        abstract = True


class EffectiveDatedQuerySet(models.QuerySet):
    def active_on(self, on_date):
        return self.filter(effective_from__lte=on_date).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=on_date)
        )


class EffectiveDatedModel(TimeStampedModel):
    """Government rules that change over time. Add a new row; never edit an old one."""
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    source = models.CharField(max_length=255, blank=True, help_text='Notification or section reference')

    objects = EffectiveDatedQuerySet.as_manager()

    class Meta:
        abstract = True