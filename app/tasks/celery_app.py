from celery import Celery

from app.core.config import settings


celery_app = Celery("skillrag", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_always_eager = settings.celery_task_always_eager
celery_app.conf.task_serializer = "json"
celery_app.conf.accept_content = ["json"]
celery_app.conf.result_serializer = "json"
celery_app.conf.timezone = "UTC"

celery_app.autodiscover_tasks(["app.tasks"])

# Garante registro explícito das tasks no bootstrap do worker.
import app.tasks.workers  # noqa: E402,F401
