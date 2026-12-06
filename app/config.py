import json
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    api_keys_json: str = '{"local-general-key":"general","local-hr-key":"hr","local-finance-key":"finance"}'
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    lm_studio_base_url: str = "http://localhost:8002/v1"
    lm_studio_model: str = "prism-ml/bonsai-27b"
    lm_studio_api_key: str = "sk-lm-Wn7coSBa:9hPLN1VfyboNGU2Y8Eox"

    llm_timeout: int = 15
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "knowledge_sections"
    database_url: str = "postgresql://ska:ska_dev_password@localhost:5432/ska"
    docs_dir: str = "sample_docs"
    retrieval_top_k: int = 12
    rerank_top_k: int = 8
    log_level: str = "INFO"

    @property
    def api_keys(self) -> dict[str, str]:
        try:
            value = json.loads(self.api_keys_json)
            if not isinstance(value, dict) or any(v not in {"hr", "finance", "general"} for v in value.values()):
                raise ValueError("API key mapping must map keys to hr, finance or general")
            return value
        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError("API_KEYS_JSON must be a JSON object") from exc

settings = Settings()
