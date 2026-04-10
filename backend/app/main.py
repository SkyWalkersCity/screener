from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import auth as auth_routes
from app.routes import resumes as resume_routes
from app.routes import batches as batch_routes

app = FastAPI(title="Resume Social Validator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router, prefix="/auth", tags=["auth"])
app.include_router(resume_routes.router, prefix="/resumes", tags=["resumes"])
app.include_router(batch_routes.router, prefix="/batches", tags=["batches"])


@app.get("/health")
def health():
    return {"ok": True}
