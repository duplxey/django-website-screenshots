from uuid import uuid4

from celery import shared_task
from django.core.files.base import ContentFile
from django.utils import timezone

from .models import STATUS_FAILED, STATUS_SUCCESS, Screenshot
from .utils import take_screenshot


@shared_task
def capture_screenshot_task(screenshot_id, url, full_page=True):
    records = Screenshot.objects.filter(pk=screenshot_id)
    screenshot = records.first()
    if screenshot is None:
        return None

    try:
        image = take_screenshot(url, full_page=full_page)
        screenshot.file.save(
            f"{uuid4()}.png",
            ContentFile(image),
            save=False,
        )
        # The capture can finish after the user has deleted its row.
        if not records.update(
            file=screenshot.file.name, status=STATUS_SUCCESS, updated_at=timezone.now(),
        ):
            screenshot.file.delete(save=False)
            return None
    except Exception:
        records.update(
            status=STATUS_FAILED,
            updated_at=timezone.now(),
        )
        raise

    return screenshot.file.name
