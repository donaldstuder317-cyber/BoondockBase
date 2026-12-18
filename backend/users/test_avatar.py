import io
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient, APITestCase

User = get_user_model()

URL = "/api/auth/profile/avatar/"
PROFILE_URL = "/api/auth/profile/"
PASSWORD = "Sup3r-Secret-Pass!"
MEDIA = tempfile.mkdtemp(prefix="boondock-test-media-")  # tests never write into the real media folder


def image_bytes(fmt="PNG", size=(600, 400), mode="RGB", color="red", **save_kwargs):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, fmt, **save_kwargs)
    return buffer.getvalue()


def upload(data, name="photo.png", content_type="image/png"):
    return {"avatar": SimpleUploadedFile(name, data, content_type=content_type)}


@override_settings(MEDIA_ROOT=MEDIA)
class AvatarTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(username="shutter", email="s@example.com", password=PASSWORD)
        self.client.force_authenticate(self.user)

    def stored_path(self):
        self.user.refresh_from_db()
        return Path(self.user.avatar.path)

    def test_a_new_account_has_no_photo(self):
        self.assertIsNone(self.client.get(PROFILE_URL).data["avatar_url"])

    def test_upload_is_reencoded_to_a_256_square_jpeg(self):
        res = self.client.post(URL, upload(image_bytes("PNG", (600, 400))), format="multipart")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["avatar_url"].startswith("/media/avatars/"))
        self.assertTrue(res.data["avatar_url"].endswith(".jpg"))
        with Image.open(self.stored_path()) as stored:
            self.assertEqual(stored.format, "JPEG")
            self.assertEqual(stored.size, (256, 256))

    def test_the_stored_name_is_random_not_the_uploaded_name(self):
        res = self.client.post(URL, upload(image_bytes(), name="../../etc/passwd.png"), format="multipart")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("passwd", res.data["avatar_url"])
        self.assertNotIn("..", res.data["avatar_url"])

    def test_exif_metadata_is_stripped(self):
        exif = Image.Exif()
        exif[0x010E] = "secret location"  # ImageDescription
        data = image_bytes("JPEG", (400, 400), exif=exif.tobytes())
        self.assertIn(b"secret location", data)  # the test file really carries it
        self.client.post(URL, upload(data, "p.jpg", "image/jpeg"), format="multipart")
        stored = self.stored_path()
        self.assertNotIn(b"secret location", stored.read_bytes())
        with Image.open(stored) as image:
            self.assertEqual(len(image.getexif()), 0)

    def test_transparent_png_is_flattened_onto_the_app_background(self):
        data = image_bytes("PNG", (300, 300), mode="RGBA", color=(0, 0, 0, 0))
        self.client.post(URL, upload(data), format="multipart")
        with Image.open(self.stored_path()) as image:
            pixel = image.getpixel((10, 10))
        for got, want in zip(pixel, (241, 237, 224)):
            self.assertLessEqual(abs(got - want), 6)

    def test_replacing_a_photo_deletes_the_old_file(self):
        self.client.post(URL, upload(image_bytes()), format="multipart")
        first = self.stored_path()
        self.client.post(URL, upload(image_bytes(color="blue")), format="multipart")
        second = self.stored_path()
        self.assertNotEqual(first, second)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())

    def test_removing_a_photo(self):
        self.client.post(URL, upload(image_bytes()), format="multipart")
        path = self.stored_path()
        res = self.client.delete(URL)
        self.assertEqual(res.status_code, 204)
        self.assertFalse(path.exists())
        self.assertIsNone(self.client.get(PROFILE_URL).data["avatar_url"])

    def test_removing_when_there_is_no_photo_is_fine(self):
        self.assertEqual(self.client.delete(URL).status_code, 204)

    def test_files_that_are_not_images_are_rejected(self):
        samples = {
            "text": b"hello",
            "html": b"<script>alert(1)</script>",
            "svg": b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        }
        for label, data in samples.items():
            with self.subTest(label):
                res = self.client.post(URL, upload(data, "photo.jpg", "image/jpeg"), format="multipart")
                self.assertEqual(res.status_code, 400)
                self.assertEqual(res.data["avatar"][0], "That file isn't a valid image")

    def test_other_image_formats_are_rejected_by_content(self):
        res = self.client.post(URL, upload(image_bytes("GIF"), "photo.jpg", "image/jpeg"), format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["avatar"][0], "Use a JPEG, PNG or WebP image")

    def test_a_truncated_image_is_rejected(self):
        data = image_bytes("PNG", (600, 600))
        res = self.client.post(URL, upload(data[: len(data) // 2]), format="multipart")
        self.assertEqual(res.status_code, 400)

    @override_settings(AVATAR_MAX_UPLOAD_BYTES=1000)
    def test_a_file_over_the_size_limit_is_rejected(self):
        res = self.client.post(URL, upload(b"x" * 2000), format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["avatar"][0], "Image is too large (5 MB maximum)")

    def test_an_image_with_too_many_pixels_is_rejected(self):
        data = image_bytes("PNG", (5000, 5000), mode="L", color=0)  # tiny file, 25 million pixels
        res = self.client.post(URL, upload(data), format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["avatar"][0], "Image dimensions are too large")

    def test_a_missing_file_is_a_400(self):
        res = self.client.post(URL, {}, format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["avatar"][0], "Choose an image to upload")

    def test_json_bodies_are_not_accepted(self):
        res = self.client.post(URL, {"avatar": "x"}, format="json")
        self.assertEqual(res.status_code, 415)

    def test_you_must_be_signed_in(self):
        res = APIClient().post(URL, upload(image_bytes()), format="multipart")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(APIClient().delete(URL).status_code, 401)

    def test_uploads_are_rate_limited(self):
        small = image_bytes("PNG", (50, 50))
        statuses = [
            self.client.post(URL, upload(small), format="multipart").status_code for _ in range(11)
        ]
        self.assertEqual(statuses[:10], [200] * 10)
        self.assertEqual(statuses[10], 429)

    def test_one_users_photo_is_not_touched_by_another(self):
        other = User.objects.create_user(username="other", email="o@example.com", password=PASSWORD)
        self.client.post(URL, upload(image_bytes()), format="multipart")
        mine = self.stored_path()
        self.client.force_authenticate(other)
        self.client.delete(URL)  # the other user has no photo: this must not touch mine
        self.assertTrue(mine.exists())
