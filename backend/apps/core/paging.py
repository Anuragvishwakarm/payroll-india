from functools import reduce
from operator import or_

from django.db.models import Q
from rest_framework.pagination import PageNumberPagination


class OptionalPageNumberPagination(PageNumberPagination):
    """Pages only when the request asks for a page (?page= or ?page_size=). Without either, the whole list
    comes back as before, so dropdowns and pickers that load a full list keep working."""
    page_size = 50
    page_size_query_param = 'page_size'
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        params = request.query_params
        if 'page' not in params and 'page_size' not in params:
            return None
        return super().paginate_queryset(queryset, request, view)


def search(queryset, term, fields):
    """Case-insensitive 'contains' search. Every word (up to 6) must be found in at least one of the fields."""
    for word in (term or '').strip()[:100].split()[:6]:
        queryset = queryset.filter(reduce(or_, (Q(**{f'{field}__icontains': word}) for field in fields)))
    return queryset
