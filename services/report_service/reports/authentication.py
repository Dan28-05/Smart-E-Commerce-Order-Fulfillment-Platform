import requests
from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed


class AuthServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Dịch vụ xác thực hiện không khả dụng."


class VerifiedUser:
    is_authenticated = True

    def __init__(self, user_id):
        self.pk = user_id


class AuthServiceAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if len(parts) != 2 or parts[0].lower() != b"bearer":
            raise AuthenticationFailed("Cần cung cấp access token dạng Bearer.")
        try:
            token = parts[1].decode("ascii")
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed("Access token không hợp lệ.") from exc

        try:
            response = requests.get(
                settings.AUTH_SERVICE_USER_URL,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                timeout=5,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise AuthServiceUnavailable() from exc
        if response.status_code in (401, 403):
            raise AuthenticationFailed("Access token không hợp lệ hoặc đã hết hạn.")
        if response.status_code != 200:
            raise AuthServiceUnavailable()
        try:
            user_id = response.json()["id"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AuthServiceUnavailable() from exc
        return VerifiedUser(user_id), None


class AuthServiceAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = AuthServiceAuthentication
    name = "bearerAuth"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
