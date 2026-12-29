import os
from dataclasses import dataclass, field

DEV_SECRET = "dev-only-change-me-in-env-file-please"

@dataclass
class Settings:
    app_env: str = "development"
    jwt_secret: str = DEV_SECRET
    jwt_expire_minutes: int = 60
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "ai_business_intelligence"
    cors_origins: list = field(default_factory=lambda: ["http://localhost:3000"])
    auth_rate_limit_per_minute: int = 30
    bcrypt_rounds: int = 12
    max_upload_mb: int = 10
    max_dataset_rows: int = 50000
    analyst_rate_limit_per_minute: int = 20
    # Optional language model for the full AI assistant: query
    # understanding plus conversational answers grounded in a facts
    # packet calculated in Python. Empty means the deterministic
    # rule-based engine answers calculable questions, labelled
    # honestly on every answer.
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: int = 20

    @classmethod
    def from_env(cls):
        origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
        s = cls(
            app_env=os.getenv("APP_ENV", "development"),
            jwt_secret=os.getenv("JWT_SECRET", DEV_SECRET),
            jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "60")),
            mongodb_uri=os.getenv("MONGODB_URI", "mongodb://localhost:27017"),
            mongodb_db_name=os.getenv("MONGODB_DB_NAME", "ai_business_intelligence"),
            cors_origins=origins,
            auth_rate_limit_per_minute=int(os.getenv("AUTH_RATE_LIMIT_PER_MINUTE", "30")),
            bcrypt_rounds=int(os.getenv("BCRYPT_ROUNDS", "12")),
            max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "10")),
            max_dataset_rows=int(os.getenv("MAX_DATASET_ROWS", "50000")),
            analyst_rate_limit_per_minute=int(
                os.getenv("ANALYST_RATE_LIMIT_PER_MINUTE", "20")),
            llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
            llm_model=os.getenv("LLM_MODEL", "").strip(),
            llm_base_url=os.getenv("LLM_BASE_URL", "").strip(),
            llm_timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "20")),
        )
        s.validate()
        return s

    def validate(self):
        if self.app_env == "production":
            if self.jwt_secret == DEV_SECRET or len(self.jwt_secret) < 32:
                raise RuntimeError("JWT_SECRET must be a long random value in production")
        if self.jwt_expire_minutes <= 0:
            raise RuntimeError("JWT_EXPIRE_MINUTES must be positive")
        if self.max_upload_mb <= 0:
            raise RuntimeError("MAX_UPLOAD_MB must be positive")
        if self.max_dataset_rows <= 0:
            raise RuntimeError("MAX_DATASET_ROWS must be positive")
        if self.analyst_rate_limit_per_minute <= 0:
            raise RuntimeError("ANALYST_RATE_LIMIT_PER_MINUTE must be positive")
        if self.llm_timeout_seconds <= 0:
            raise RuntimeError("LLM_TIMEOUT_SECONDS must be positive")
