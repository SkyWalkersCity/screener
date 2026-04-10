from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Postgres
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "screener"
    postgres_user: str = "screener"
    postgres_password: str = "screener"

    # RabbitMQ
    rabbitmq_host: str = "localhost"
    rabbitmq_port: int = 5672
    rabbitmq_user: str = "guest"
    rabbitmq_password: str = "guest"

    # JWT
    jwt_secret: str = "change-me"
    jwt_alg: str = "HS256"
    jwt_expire_minutes: int = 1440

    # LLM
    llm_provider: str = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-flash"

    # GitHub
    github_token: str = ""

    # Storage
    upload_dir: str = "./storage/uploads"
    linkedin_fixtures_dir: str = "./linkedin_fixtures"

    # Circuit breakers
    cb_failure_threshold: int = 5
    cb_open_seconds: int = 60

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
