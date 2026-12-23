from rest_framework.throttling import SimpleRateThrottle


class LoginThrottle(SimpleRateThrottle):
    """Limits sign-in attempts per username. The API sits behind the Next.js proxy, so the client IP is
    the proxy's and cannot be used to tell users apart."""
    scope = 'login'

    def get_cache_key(self, request, view):
        data = request.data
        username = str(data.get('username', '')).strip().lower()[:150] if hasattr(data, 'get') else ''
        if not username:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': username}
class ResetRequestThrottle(SimpleRateThrottle):
    """Limits reset emails per username or email typed, so one person cannot be flooded with emails.
    It counts unknown names too, so the answer never shows whether an account exists."""
    scope = 'reset'

    def get_cache_key(self, request, view):
        data = request.data
        ident = str(data.get('identifier', '')).strip().lower()[:254] if hasattr(data, 'get') else ''
        if not ident:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': ident}


class ResetConfirmThrottle(SimpleRateThrottle):
    """Limits attempts to use one reset link (guessing a token)."""
    scope = 'reset_confirm'

    def get_cache_key(self, request, view):
        data = request.data
        ident = str(data.get('uid', '')).strip()[:40] if hasattr(data, 'get') else ''
        if not ident:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': ident}
