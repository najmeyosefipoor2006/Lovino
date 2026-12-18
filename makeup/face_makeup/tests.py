import base64
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile

import cv2
import numpy as np
from django.test import SimpleTestCase
from django.urls import reverse

from .services.makeup_renderer import OUTER_LIP, INNER_LIP, apply_makeup, _points_mask


class MakeupTests(SimpleTestCase):
    def test_preset_page_exposes_ten_looks(self):
        response = self.client.get(reverse("upload_page"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.count(b'class="secondary preset-button"'), 10)

    def test_lip_tint_stays_inside_landmark_boundary(self):
        image = np.full((200, 200, 3), 150, dtype=np.uint8)
        landmarks = np.full((478, 2), (100, 100), dtype=np.float32)
        for indices, rx, ry in ((OUTER_LIP, 40, 20), (INNER_LIP, 20, 6)):
            for i, idx in enumerate(indices):
                angle = 2 * np.pi * i / len(indices)
                landmarks[idx] = (100 + rx * np.cos(angle), 100 + ry * np.sin(angle))
        result = apply_makeup(image, landmarks, lipstick_strength=.8, blush_opacity=0)
        outer = _points_mask(image.shape, np.round(landmarks[OUTER_LIP]).astype(np.int32))
        inner = _points_mask(image.shape, np.round(landmarks[INNER_LIP]).astype(np.int32))
        self.assertTrue(np.any(result != image))
        self.assertTrue(np.array_equal(result[outer == 0], image[outer == 0]))
        self.assertTrue(np.array_equal(result[inner == 1], image[inner == 1]))


class ProductAndResponseTests(SimpleTestCase):
    def test_catalogue_has_documented_shades_and_working_try_on_form(self):
        response = self.client.get(reverse("shop_page"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.count(b'class="try-product"'), 51)
        self.assertContains(response, "Our Juliet")
        self.assertContains(response, "Midnight Mulberry")
        self.assertContains(response, reverse("process_makeup"))
        foundation = self.client.get(reverse("shop_page"), {"category": "foundation", "brand": "Callista"})
        self.assertEqual(foundation.content.count(b'class="try-product"'), 8)
        self.assertContains(foundation, "Total Perfecting Foundation")
        self.assertNotContains(foundation, "Cover-Up Concealer")
        concealer = self.client.get(reverse("shop_page"), {"category": "concealer"})
        self.assertEqual(concealer.content.count(b'class="try-product"'), 15)
        self.assertContains(concealer, "Cover-Up Concealer")
        empty = self.client.get(reverse("shop_page"), {"category": "blush"})
        self.assertNotContains(empty, "Our Juliet")

    @mock.patch("face_makeup.views.get_face_detector")
    def test_processing_returns_a_decodable_image_and_three_paragraphs(self, get_detector):
        image = np.full((200, 200, 3), 150, dtype=np.uint8)
        landmarks = np.full((478, 2), (100, 100), dtype=np.float32)
        for indices, rx, ry in ((OUTER_LIP, 40, 20), (INNER_LIP, 20, 6)):
            for i, idx in enumerate(indices):
                angle = 2 * np.pi * i / len(indices)
                landmarks[idx] = (100 + rx * np.cos(angle), 100 + ry * np.sin(angle))
        get_detector.return_value.detect.return_value = landmarks
        ok, encoded = cv2.imencode(".jpg", image)
        self.assertTrue(ok)
        upload = SimpleUploadedFile("face.jpg", encoded.tobytes(), content_type="image/jpeg")
        response = self.client.post(reverse("process_makeup"), {
            "image": upload, "lipstick_color": "#B65047",
            "lipstick_strength": "0.75", "blush_opacity": "0",
        })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["success"])
        header, data = payload["image_url"].split(",", 1)
        self.assertEqual(header, "data:image/jpeg;base64")
        result = cv2.imdecode(np.frombuffer(base64.b64decode(data), dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(result.shape, image.shape)
        self.assertEqual(len(payload["analysis"]["paragraphs"]), 3)
        self.assertFalse(payload["analysis"]["reliable"])

    def test_missing_upload_gives_a_clear_error(self):
        response = self.client.post(reverse("process_makeup"), {})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["success"])


class ComplexionProductTests(SimpleTestCase):
    @mock.patch("face_makeup.views.analyze_face", return_value={"paragraphs": []})
    @mock.patch("face_makeup.views.apply_makeup")
    @mock.patch("face_makeup.views.get_face_detector")
    def test_foundation_and_concealer_parameters_reach_renderer(self, get_detector, renderer, analysis):
        image = np.full((100, 100, 3), 150, dtype=np.uint8)
        get_detector.return_value.detect.return_value = np.zeros((478, 2), dtype=np.float32)
        renderer.return_value = image
        _, encoded = cv2.imencode(".jpg", image)
        response = self.client.post(reverse("process_makeup"), {
            "image": SimpleUploadedFile("face.jpg", encoded.tobytes(), content_type="image/jpeg"),
            "use_concealer": "true", "concealer_color": "#EBCEB4", "concealer_opacity": "0.30",
            "use_foundation": "false", "lipstick_strength": "0", "blush_opacity": "0",
        })
        self.assertEqual(response.status_code, 200)
        params = renderer.call_args.kwargs
        self.assertTrue(params["use_concealer"])
        self.assertFalse(params["use_foundation"])
        self.assertEqual(params["concealer_color"], "#EBCEB4")
        self.assertEqual(params["lipstick_strength"], 0)


class GuideAndExamplesTests(SimpleTestCase):
    def test_salon_guide_and_detail_are_explicitly_fictional(self):
        response = self.client.get(reverse("salons_page"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.count(b'class="salon-card"'), 30)
        self.assertContains(response, "اطلاعات نمایشی")
        filtered = self.client.get(reverse("salons_page"), {"style": "russian"})
        self.assertEqual(filtered.content.count(b'class="salon-card"'), 3)
        self.assertContains(filtered, "روسی")
        detail = self.client.get(reverse("salon_detail", args=[1]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "تصاویر با هوش مصنوعی ساخته شده‌اند")
        self.assertContains(detail, "موقعیت نمایشی")
        self.assertEqual(self.client.get(reverse("salon_detail", args=[999])).status_code, 404)

    @mock.patch("face_makeup.views.analyze_face")
    @mock.patch("face_makeup.views.get_face_detector")
    def test_reliable_analysis_returns_decodable_style_examples(self, detector, analyze):
        image = np.full((100, 100, 3), 150, dtype=np.uint8)
        detector.return_value.detect.return_value = np.full((478, 2), 50, dtype=np.float32)
        analyze.return_value = {"reliable": True, "paragraphs": [], "recommendations": [
            {"name": "نود", "preset": "nude", "reason": "سبک ملایم"}]}
        _, encoded = cv2.imencode(".jpg", image)
        response = self.client.post(reverse("process_makeup"), {
            "image": SimpleUploadedFile("face.jpg", encoded.tobytes(), content_type="image/jpeg"),
            "include_style_examples": "true"})
        self.assertEqual(response.status_code, 200)
        example = response.json()["style_examples"][0]
        self.assertEqual(example["preset"], "nude")
        decoded = cv2.imdecode(np.frombuffer(base64.b64decode(example["image_url"].split(",", 1)[1]), dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(decoded.shape, image.shape)


class FaceQualityTests(SimpleTestCase):
    def test_dark_blurred_image_has_actionable_quality_feedback(self):
        from .services.face_analysis import analyze_face
        p = np.full((478, 2), (200, 200), dtype=np.float32)
        for index, point in {10:(200,60),152:(200,340),234:(80,200),454:(320,200),
                             33:(130,165),133:(175,165),263:(270,165),362:(225,165),
                             61:(165,260),291:(235,260),1:(200,190)}.items():
            p[index] = point
        result = analyze_face(p, np.zeros((400,400,3), dtype=np.uint8))
        self.assertFalse(result['reliable'])
        self.assertTrue(any('تاریک' in issue for issue in result['quality']['issues']))
        self.assertTrue(any('تار' in issue for issue in result['quality']['issues']))
        self.assertNotIn('observations', result)

    def test_quality_analysis_exposes_observations_and_plan(self):
        from .services.face_analysis import analyze_face
        p = np.full((478, 2), (200, 200), dtype=np.float32)
        points = {10:(200,60),152:(200,340),234:(80,200),454:(320,200),1:(200,190),
                  33:(130,165),133:(175,165),263:(270,165),362:(225,165),
                  61:(165,260),291:(235,260),0:(200,251),17:(200,269),
                  159:(153,160),145:(153,171),386:(247,160),374:(247,171),
                  105:(153,135),334:(247,135),172:(120,270),397:(280,270)}
        for index, point in points.items(): p[index] = point
        image = np.random.default_rng(42).integers(80,180,(400,400,3),dtype=np.uint8)
        result = analyze_face(p, image)
        self.assertTrue(result['reliable'])
        self.assertEqual(len(result['observations']), 3)
        self.assertEqual(len(result['plan']), 4)
        self.assertEqual(len(result['recommendations']), 3)
        customized = analyze_face(p, image, 'romantic')
        self.assertEqual(customized['recommendations'][0]['preset'], 'bridal')
        self.assertEqual(len(customized['recommendations']), 3)
        self.assertIn('انتخاب شما', customized['recommendations'][0]['reason'])


class HomeAndStyleTests(SimpleTestCase):
    def test_home_links_to_all_sections_and_each_style(self):
        from .views import PRESETS
        response = self.client.get(reverse('home_page'))
        self.assertEqual(response.status_code, 200)
        for name in ('upload_page', 'shop_page', 'salons_page'):
            self.assertContains(response, reverse(name))
        for key in PRESETS:
            self.assertContains(response, reverse('style_page', args=[key]))

    def test_style_pages_have_twenty_gallery_controls_and_links(self):
        from .views import PRESETS
        for key in PRESETS:
            response = self.client.get(reverse('style_page', args=[key]))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content.count(b'data-gallery-image'), 20)
            self.assertContains(response, '?style=' + key)
        self.assertEqual(self.client.get(reverse('style_page', args=['unknown'])).status_code, 404)


class PreferenceRequestTests(SimpleTestCase):
    @mock.patch('face_makeup.views.apply_makeup')
    @mock.patch('face_makeup.views.analyze_face', return_value={'reliable': False, 'paragraphs': []})
    @mock.patch('face_makeup.views.get_face_detector')
    def test_selected_preference_reaches_analysis(self, detector, analysis, renderer):
        image = np.full((100,100,3), 150, dtype=np.uint8)
        detector.return_value.detect.return_value = np.zeros((478,2), dtype=np.float32)
        renderer.return_value = image
        _, encoded = cv2.imencode('.jpg', image)
        response = self.client.post(reverse('process_makeup'), {
            'image': SimpleUploadedFile('face.jpg', encoded.tobytes(), content_type='image/jpeg'),
            'style_preference': 'romantic',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(analysis.call_args.args[2], 'romantic')
