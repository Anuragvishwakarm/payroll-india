class TenantQuerysetMixin:
    """Filters every query to the user's company and stamps it on create."""

    def get_queryset(self):
        return super().get_queryset().filter(company=self.request.user.company)

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)