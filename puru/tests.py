from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from .models import Asset, Encounter, Enrollment, Event, Page, PreviewBlock, Profile, Sticker, Variant, claim_digest


class PuruFlow(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.sam, cls.mia, cls.jo = [get_user_model().objects.create_user(username=n) for n in ("sam","mia","jo")]
        Profile.objects.create(user=cls.mia, nickname="Visible Mia", bio="Private sentence", share_name=True)
        artwork = Asset.objects.create(title="Coral flower", image="art/sample.png")
        cls.variant = Variant.objects.create(sku="hana-pink", artwork=artwork, shape="Hana", colour="Coral")
        cls.tag = Sticker.objects.create(variant=cls.variant, batch="test", owner=cls.mia, claimed_at=timezone.now())

    def test_tap_before_any_event_is_personal_and_persists_into_future_rosters(self):
        self.client.force_login(self.sam)
        tap = reverse("encounter", args=[self.tag.public_token])
        self.assertContains(self.client.get(reverse("tag", args=[self.tag.public_token])), 'id="record"')
        for _ in range(2):
            self.assertContains(self.client.post(tap, follow=True), "Tap saved")
        self.assertEqual(Encounter.objects.count(), 1)
        for days in (7,14):
            start = timezone.now() + timedelta(days=days)
            event = Event.objects.create(host=self.mia, title="Walk", venue="Park", published=True,
                                         starts_at=start, ends_at=start+timedelta(hours=1))
            for member in (self.sam,self.mia,self.jo):
                Enrollment.objects.create(event=event,member=member)
            url = reverse("event", args=[event.pk])
            for member, expected in [(self.sam,True),(self.mia,False),(self.jo,False)]:
                self.client.force_login(member)
                response = self.client.get(url)
                self.assertEqual(b"Tapped by you" in response.content, expected)
                marked = [p["id"] for p in response.context["people"] if p["marked"]]
                self.assertEqual(marked,[self.mia.pk] if expected else [])

    def test_public_projection_and_disabled_tag(self):
        url = reverse("tag", args=[self.tag.public_token])
        self.assertContains(self.client.get(url), "Visible Mia")
        self.assertNotContains(self.client.get(url), "Private sentence")
        self.assertEqual(self.client.get(reverse("avatar", args=[self.tag.public_token])).status_code,404)
        self.assertEqual(Encounter.objects.count(),0)
        self.client.force_login(self.mia)
        self.assertEqual(self.client.post(reverse("encounter", args=[self.tag.public_token])).status_code,403)
        Sticker.objects.filter(pk=self.tag.pk).update(enabled=False)
        self.assertEqual(self.client.get(url).status_code,404)

    def test_claim_binds_exact_variant_and_cannot_be_reclaimed(self):
        new = Sticker.objects.create(variant=self.variant,batch="new",claim_hash=claim_digest("private-code"))
        url = reverse("claim", args=[new.public_token])
        self.client.force_login(self.sam)
        self.assertEqual(self.client.post(url,{"code":"other"}).status_code,409)
        self.assertContains(self.client.post(url,{"code":"private-code"},follow=True),reverse("art",args=["variant",self.variant.pk]))
        new.refresh_from_db()
        self.assertEqual((new.owner_id,new.claim_hash),(self.sam.pk,""))
        self.client.force_login(self.jo)
        self.assertEqual(self.client.post(url,{"code":"private-code"}).status_code,409)
        self.assertFalse(Encounter.objects.exists())

    def test_published_resources_and_staff_permissions(self):
        self.client.force_login(self.jo)
        self.assertRedirects(self.client.get("/manage/"),"/manage/login/?next=/manage/",fetch_redirect_response=False)
        staff = get_user_model().objects.create_superuser("test-operator")
        self.client.force_login(staff)
        self.assertContains(self.client.get("/manage/"),"Purupurugo management")
        for name in ("asset","previewblock","profile","event","sticker","variant","page"):
            self.assertEqual(self.client.get(f"/manage/puru/{name}/").status_code,200)
        self.assertEqual(self.client.post("/manage/puru/page/add/",{
            "slug":"rules","language":"en","title":"Meet in a public place","body":"Published by staff",
            "published":"on","_save":"Save"}).status_code,302)
        self.client.logout()
        self.assertContains(self.client.get("/p/en/rules/"),"Published by staff")
        PreviewBlock.objects.create(page="how",language="en",selector="h1",text="Hello")
        self.assertEqual(self.client.get("/app/preview/how/").json()["blocks"][0]["text"],"Hello")
        self.assertFalse(self.client.get("/app/preview/how/").json()["editor"])
        self.assertFalse(self.client.get("/app/preview/how/?lang=zh").json()["blocks"])
        for page,_ in PreviewBlock.pages:
            response=self.client.get("/"+page+".html")
            self.assertContains(response,"Private preview")
            self.assertContains(response,"/static/puru/preview.js")

    def test_staff_login_with_same_origin_browser_form(self):
        admin = get_user_model().objects.create_superuser("local-operator", password="test-only-pass")
        browser = Client(enforce_csrf_checks=True)
        url = reverse("admin:login")
        form = browser.get(url)
        self.assertEqual(form.headers["Referrer-Policy"], "same-origin")
        credentials = {"username": admin.username, "password": "test-only-pass", "next": reverse("admin:index")}
        self.assertEqual(browser.post(url, credentials, HTTP_ORIGIN="http://testserver").status_code, 403)
        credentials["csrfmiddlewaretoken"] = form.context["csrf_token"]
        self.assertRedirects(browser.post(url, credentials, HTTP_ORIGIN="http://testserver"), reverse("admin:index"))

    def test_join_calendar_and_personal_memory(self):
        from tempfile import TemporaryDirectory
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        from .models import MemoryPin

        start = timezone.now() + timedelta(days=8)
        event = Event.objects.create(title="Market morning", venue="Town square", published=True,
                                     host=self.mia, starts_at=start)
        self.client.force_login(self.sam)
        self.client.post(reverse("join", args=[event.pk]))
        self.assertContains(self.client.get(reverse("itinerary")), event.title)
        calendar = reverse("calendar") + "?month=" + timezone.localdate(start).strftime("%Y-%m")
        self.assertContains(self.client.get(calendar), event.title)
        pin_url = reverse("pin", args=[event.pk])
        self.assertEqual(self.client.get(pin_url).status_code, 404)
        future = Event.objects.get(pk=event.pk)
        future.starts_at = timezone.now() - timedelta(days=1)
        future.save()
        Enrollment.objects.create(member=self.mia, event=event)
        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            picture = BytesIO()
            Image.new("RGB", (24, 24)).save(picture, format="PNG")
            image = SimpleUploadedFile("photo.png", picture.getvalue(), content_type="image/png")
            self.assertRedirects(self.client.post(pin_url, {"caption":"A shared morning","photo":image,
                                                           "companions":[self.mia.pk]}), reverse("wall"))
            pin = MemoryPin.objects.get(owner=self.sam, event=event)
            self.assertContains(self.client.get(reverse("wall")), "A shared morning")
            self.assertContains(self.client.get(reverse("wall")), "Visible Mia")
            self.assertEqual(self.client.get(reverse("pin_photo", args=[pin.pk])).status_code, 200)
            self.assertContains(self.client.get(reverse("post_plan"), {"again":pin.pk}), "Town square")
            self.client.force_login(self.jo)
            self.assertNotContains(self.client.get(reverse("wall")), "A shared morning")
            self.assertEqual(self.client.get(reverse("pin_photo", args=[pin.pk])).status_code, 404)
            self.assertEqual(self.client.get(reverse("post_plan"), {"again":pin.pk}).status_code, 404)

    def test_published_member_plan_is_visible_from_original_site(self):
        self.client.force_login(self.sam)
        start = timezone.localtime(timezone.now()) + timedelta(days=3)
        posted = self.client.post(reverse("post_plan"), {"title":"Local walk","venue":"Park gate",
                                  "starts_at":start.strftime("%Y-%m-%dT%H:%M"),"capacity":4})
        event = Event.objects.get(title="Local walk")
        self.assertRedirects(posted, reverse("event", args=[event.pk]))
        live = self.client.get(reverse("preview_data", args=["plans"])).json()["plans"][f"event-{event.pk}"]
        self.assertEqual((live["going"],live["joined"],live["extra"]), (1,True,True))
        self.assertContains(self.client.get(reverse("itinerary")), "Local walk")
        self.assertNotContains(self.client.get(reverse("itinerary")), 'href="/manage/"')
