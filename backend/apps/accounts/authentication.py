"""JWT sign-in that can be ended from the server.

Every token carries "sv", the user's session_version when it was issued. When the number on the user is raised
(password change or reset, admin set-password, deactivation, "sign out of other devices") every older token stops
working on its next request. Tokens issued before this existed have no "sv" and count as 0.
"""
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class SessionJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if validated_token.get('sv', 0) != user.session_version:
            raise AuthenticationFailed('Your session has ended. Please sign in again.', code='session_ended')
        return user