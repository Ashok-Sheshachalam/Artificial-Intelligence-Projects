import logging
import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from .models import ChatRequest, GatewayResponse
from .gateway import Gateway, load_policy
from .providers import make_provider

logging.basicConfig(level=logging.INFO)

def create_app(gateway: Gateway | None = None) -> FastAPI:
    if gateway is None:
        path = os.getenv('POLICY_PATH', str(Path(__file__).resolve().parent.parent / 'policy.yaml'))
        gateway = Gateway(load_policy(path), make_provider())
    app = FastAPI(title='GuardLayer AI', version='0.1.0')
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # Default FastAPI error details can echo raw input.
        return JSONResponse(status_code=422, content={'error': 'Invalid request body'})
    @app.get('/health')
    def health(): return {'status': 'ok', 'policy_version': gateway.policy.version}
    @app.post('/chat', response_model=GatewayResponse)
    def chat(req: ChatRequest): return gateway.chat(req.message)
    return app

app = create_app()
