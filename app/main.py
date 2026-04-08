import logging

from fastapi import FastAPI

from app.api import health, twilio_webhook

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(title="Voice AI Platform")
app.include_router(twilio_webhook.router, prefix="/twilio")
app.include_router(health.router)
