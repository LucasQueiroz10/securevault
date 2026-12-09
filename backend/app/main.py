from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import audit, auth, categories, credentials
from app.core.config import settings
from app.core.observability import (
    ACTIVE_SESSIONS,
    APP_INFO,
    logger,
    metrics_response,
    observe_request,
    setup_logging,
)
from app.core.sessions import session_store

setup_logging(settings.log_level)
APP_INFO.labels(settings.app_version).set(1)
# Calculado na hora da coleta, a partir das sessões que estão na memória.
ACTIVE_SESSIONS.set_function(session_store.active_count)

STATIC_DIR = Path(__file__).parent / "static"

# A página só carrega arquivos da própria API e não pode ser embutida em outros
# sites. A regra fica só nela porque o Swagger em /docs carrega recursos de uma CDN.
WEB_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}

PRIVATE_PREFIXES = ("/auth", "/credentials", "/categories", "/audit")

app = FastAPI(title="SecureVault API", version=settings.app_version)
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(credentials.router)
app.include_router(audit.router)


# Respostas da API podem conter senhas: o navegador e proxies não devem guardá-las.
@app.middleware("http")
async def no_store_for_vault(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(PRIVATE_PREFIXES):
        response.headers["Cache-Control"] = "no-store"
    return response


# Registrado por último para ser o mais externo: mede o tempo total da requisição.
app.middleware("http")(observe_request)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def web_interface():
    return FileResponse(STATIC_DIR / "index.html", headers=WEB_HEADERS)


# Usado pelo HEALTHCHECK da imagem e pelo pipeline para saber se a API está no ar
# e qual versão está rodando.
@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "version": settings.app_version}


# Coletado pelo Prometheus. A API só fica acessível em 127.0.0.1 e na rede
# interna do Compose, então as métricas não ficam expostas para fora.
@app.get("/metrics", include_in_schema=False)
def metrics():
    return metrics_response()


logger.info("api started", extra={"version": settings.app_version})
