import hashlib

from rest_framework.throttling import SimpleRateThrottle


class LoginIdentifierThrottle(SimpleRateThrottle):
    """Caps guesses against ONE email/username no matter how many IPs they come from."""

    scope = "login_identifier"

    def get_cache_key(self, request, view):
        identifier = request.data.get("identifier") if hasattr(request.data, "get") else None
        if not isinstance(identifier, str) or not identifier.strip():
            return None  # the serializer will reject the request anyway
        digest = hashlib.sha256(identifier.strip().lower().encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": digest}
