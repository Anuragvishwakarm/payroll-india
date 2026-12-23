from rest_framework import serializers


class CurrentCompanyDefault:
    requires_context = True

    def __call__(self, serializer_field):
        return serializer_field.context['request'].user.company


class TenantSerializer(serializers.ModelSerializer):
    company = serializers.HiddenField(default=CurrentCompanyDefault())

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        company_id = getattr(getattr(request, 'user', None), 'company_id', None)
        if company_id is None:
            return fields
        for field in fields.values():
            relation = getattr(field, 'child_relation', field)
            queryset = getattr(relation, 'queryset', None)
            if queryset is not None and any(f.name == 'company' for f in queryset.model._meta.concrete_fields):
                relation.queryset = queryset.filter(company_id=company_id)
        return fields

    def validate(self, attrs):
        company_id = self.context['request'].user.company_id
        for name, value in attrs.items():
            if name != 'company' and getattr(value, 'company_id', company_id) != company_id:
                raise serializers.ValidationError({name: 'Invalid selection.'})
        return super().validate(attrs)