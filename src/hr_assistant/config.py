from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    database_path: str = "data/database/deccan_hr.sqlite"
    handbook_pdf_path: str = "data/source/handbook.pdf"
    vectorstore_path: str = "data/vectorstore/chroma"
    app_env: str = "development"
    demo_auth_enabled: bool = True
    oidc_issuer: str = ""
    oidc_audience: str = ""
    oidc_jwks_url: str = ""
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "deccan-hr-assistant-langgraph"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
