"""Verify Supabase Auth access tokens and load the matching profile."""
import logging
from functools import cached_property

import jwt
from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed

from .models import Profile, RolePermission

logger = logging.getLogger(__name__)
_jwks = jwt.PyJWKClient(f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json", cache_keys=False, lifespan=600, timeout=10)


class AuthUnavailable(APIException):
    status_code = 503
    default_detail = "Sign-in can't be checked right now. Please try again."
    default_code = "auth_unavailable"


class User:
    """The signed-in person, as the API sees them. Role and permissions come from the database, never the token."""

    is_authenticated = True

    def __init__(self, profile, claims):
        self.profile = profile
        self.claims = claims
        self.id = profile.id
        self.email = profile.email
        self.role = profile.role

    @property
    def is_staff(self):
        return self.role.is_staff

    @property
    def customer_id(self):
        customer = getattr(self.profile, "customer", None)
        return customer.id if customer and not self.is_staff else None

    @cached_property
    def permissions(self):
        if not self.is_staff:
            return frozenset()
        return frozenset(RolePermission.objects.filter(role=self.role).values_list("permission_id", flat=True))

    def has_perm(self, key):
        return key in self.permissions


def verify_token(token):
    try:
        key = _jwks.get_signing_key_from_jwt(token).key
        return jwt.decode(token, key, algorithms=["ES256", "RS256"], audience="authenticated",
                          issuer=settings.SUPABASE_JWT_ISSUER, leeway=10,
                          options={"require": ["exp", "sub", "aud", "iss"]})
    except jwt.PyJWKClientConnectionError as exc:
        logger.error("Could not fetch Supabase signing keys: %s", exc)
        raise AuthUnavailable() from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationFailed("Your session has expired. Please sign in again.", "invalid_token") from exc


class SupabaseAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Malformed Authorization header.", "invalid_token")
        claims = verify_token(parts[1].decode("latin-1"))
        profile = Profile.objects.select_related("role", "customer").filter(id=claims["sub"]).first()
        if profile is None:
            raise AuthenticationFailed("No account matches this sign-in.", "invalid_token")
        if not profile.is_active:
            raise AuthenticationFailed("This account has been deactivated. Contact the store.", "account_inactive")
        return User(profile, claims), claims

    def authenticate_header(self, request):
        return "Bearer"


class SupabaseAuthScheme(OpenApiAuthenticationExtension):
    target_class = SupabaseAuthentication
    name = "supabaseAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
