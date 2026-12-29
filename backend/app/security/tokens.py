from datetime import datetime, timedelta, timezone
import jwt
from app.core.errors import ApiError

def create_token(user, settings):
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user["_id"]),
        "tv": user.get("token_version", 0),
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")

def decode_token(token, settings):
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise ApiError(401, "token_expired", "Your session has expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise ApiError(401, "invalid_token", "Invalid session. Please log in again.")
