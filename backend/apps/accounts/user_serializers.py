from django.contrib.auth.password_validation import validate_password as django_validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from apps.employees.models import Employee

from .models import User


def check_password(value, user=None):
    try:
        django_validate_password(value, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return value


class UserSerializer(serializers.ModelSerializer):
    """Company users. Never exposes is_staff or is_superuser, so a company admin cannot make a platform admin."""
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False, max_length=128,
                                     style={'input_type': 'password'})
    # Write-only link to an employee record; the readable form is added in to_representation.
    employee = serializers.PrimaryKeyRelatedField(queryset=Employee.objects.none(), write_only=True,
                                                  required=False, allow_null=True)
    is_self = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'email', 'role', 'is_active',
                  'last_login', 'date_joined', 'password', 'employee', 'is_self']
        read_only_fields = ['id', 'last_login', 'date_joined']

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request is not None:
            # only this company's employees can be linked
            fields['employee'].queryset = Employee.objects.filter(company_id=request.user.company_id)
        return fields

    def get_is_self(self, obj):
        request = self.context.get('request')
        return request is not None and obj.pk == request.user.pk

    def validate_username(self, value):
        if self.instance is not None and value != self.instance.username:
            raise serializers.ValidationError('The username cannot be changed.')
        return value

    def validate_password(self, value):
        return check_password(value, self.instance)

    def validate(self, attrs):
        request = self.context['request']
        if self.instance is None:
            if not attrs.get('password'):
                raise serializers.ValidationError({'password': 'This field is required.'})
        else:
            if 'password' in attrs:
                raise serializers.ValidationError({'password': 'Use the set-password action to change a password.'})
            if self.instance.pk == request.user.pk:
                # a company admin must not lock themselves out
                if 'role' in attrs and attrs['role'] != self.instance.role:
                    raise serializers.ValidationError({'role': 'You cannot change your own role.'})
                if attrs.get('is_active') is False:
                    raise serializers.ValidationError({'is_active': 'You cannot deactivate your own account.'})
        employee = attrs.get('employee')
        if employee is not None and employee.user_id and (self.instance is None or employee.user_id != self.instance.pk):
            raise serializers.ValidationError({'employee': 'This employee already has a login.'})
        return attrs

    @staticmethod
    def _link(user, employee):
        """One login per employee: move the link, or remove it when employee is None."""
        Employee.objects.filter(user=user).exclude(pk=getattr(employee, 'pk', None)).update(user=None)
        if employee is not None:
            Employee.objects.filter(pk=employee.pk).update(user=user)

    @staticmethod
    def _reload(user):
        return User.objects.select_related('employee_profile').get(pk=user.pk)

    @transaction.atomic
    def create(self, validated_data):
        employee = validated_data.pop('employee', None)
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        if employee is not None:
            self._link(user, employee)
        return self._reload(user)

    @transaction.atomic
    def update(self, instance, validated_data):
        has_link = 'employee' in validated_data
        employee = validated_data.pop('employee', None)
        user = super().update(instance, validated_data)
        if has_link:
            self._link(user, employee)
        return self._reload(user)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        profile = getattr(instance, 'employee_profile', None)
        data['employee'] = (
            {'id': profile.pk, 'employee_code': profile.employee_code, 'full_name': profile.full_name}
            if profile is not None else None)
        return data


class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def validate_password(self, value):
        return check_password(value, self.context.get('user'))