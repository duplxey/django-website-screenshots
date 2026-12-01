from unittest.mock import patch

from django.core.files.storage import default_storage
from django.test import TestCase, override_settings

from .models import STATUS_FAILED, STATUS_SUCCESS, Screenshot
from .tasks import capture_screenshot_task


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
})
class CaptureScreenshotTests(TestCase):
    def setUp(self):
        self.screenshot = Screenshot.objects.create(url="https://example.com/")

    def capture(self):
        return capture_screenshot_task.run(self.screenshot.pk, self.screenshot.url)

    def test_deletion_while_capturing_does_not_restore_the_row_or_keep_the_file(self):
        def delete_during_capture(*args, **kwargs):
            Screenshot.objects.filter(pk=self.screenshot.pk).delete()
            return b"image bytes"

        with patch("screenshots.tasks.take_screenshot", side_effect=delete_during_capture):
            self.capture()

        self.assertFalse(Screenshot.objects.filter(pk=self.screenshot.pk).exists())
        self.assertEqual(default_storage.listdir("screenshots")[1], [])

    def test_deletion_before_capture_skips_the_browser(self):
        Screenshot.objects.filter(pk=self.screenshot.pk).delete()
        with patch("screenshots.tasks.take_screenshot") as take_screenshot:
            self.assertIsNone(self.capture())
        take_screenshot.assert_not_called()

    def test_completed_capture_stores_the_image(self):
        with patch("screenshots.tasks.take_screenshot", return_value=b"image bytes"):
            filename = self.capture()

        self.screenshot.refresh_from_db()
        self.assertEqual(self.screenshot.status, STATUS_SUCCESS)
        self.assertEqual(self.screenshot.file.name, filename)
        with default_storage.open(filename) as image:
            self.assertEqual(image.read(), b"image bytes")
        default_storage.delete(filename)

    def test_capture_error_records_failure(self):
        with patch("screenshots.tasks.take_screenshot", side_effect=ValueError("capture failed")):
            with self.assertRaisesMessage(ValueError, "capture failed"):
                self.capture()

        self.screenshot.refresh_from_db()
        self.assertEqual(self.screenshot.status, STATUS_FAILED)
