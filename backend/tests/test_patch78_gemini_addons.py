import base64
import unittest
from unittest.mock import patch
import agentic

class GeminiAddonValidationTests(unittest.TestCase):
    def test_assistant_input_is_bounded(self):
        payload = agentic.CitizenAssistantIn(message="माझी तक्रार कुठे आहे?", language="Marathi")
        self.assertEqual(agentic._safe_language(payload.language), "Marathi")
        self.assertEqual(agentic._safe_language("unsupported"), "English")

    def test_photo_review_rejects_mime_mismatch(self):
        payload = agentic.PhotoReviewIn(image_base64=base64.b64encode(b"not-an-image").decode(), mime_type="image/jpeg")
        with patch.object(agentic, "GEMINI_ON", False):
            with self.assertRaises(Exception) as ctx:
                agentic.citizen_photo_review(payload, session={"role": "citizen"})
        self.assertIn("uploaded file does not match", str(ctx.exception.detail).lower())

    def test_photo_review_rejects_unsupported_mime(self):
        payload = agentic.PhotoReviewIn(image_base64=base64.b64encode(b"x").decode(), mime_type="image/gif")
        with self.assertRaises(Exception) as ctx:
            agentic.citizen_photo_review(payload, session={"role": "citizen"})
        self.assertEqual(ctx.exception.status_code, 400)

    def test_new_endpoints_are_registered(self):
        paths = {route.path for route in agentic.router.routes}
        self.assertIn("/api/agent/citizen-assistant", paths)
        self.assertIn("/api/agent/photo-review", paths)
        self.assertIn("/api/agent/officer-summary/{gid}", paths)
        self.assertIn("/api/agent/supervisor-ai-insights", paths)

if __name__ == "__main__":
    unittest.main()
