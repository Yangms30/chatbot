from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Twilio
    twilio_account_sid: str
    twilio_auth_token: str
    # Deepgram
    deepgram_api_key: str
    # ElevenLabs
    elevenlabs_api_key: str
    elevenlabs_voice_id: str
    # Anthropic
    anthropic_api_key: str
    # Supabase
    supabase_url: str
    supabase_service_role_key: str
    # Kakao (선택 — 없으면 알림톡 미발송)
    kakao_api_key: str = ""
    kakao_sender_key: str = ""
    kakao_template_code: str = ""
    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    base_url: str

    class Config:
        env_file = ".env"


settings = Settings()
