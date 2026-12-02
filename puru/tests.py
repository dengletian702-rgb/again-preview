from datetime import timedelta
from io import StringIO
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from .models import Asset, Encounter, Enrollment, Event, Page, PreviewBlock, Profile, Sticker, Variant, claim_digest


class JudgeDemoTest(TestCase):
    def test_upgrade_preserves_event_link_and_rerun_preserves_booking(self):
        sam = get_user_model().objects.create_user("sam-demo")
        mia = get_user_model().objects.create_user("mia-demo")
        beach = Event.objects.create(host=mia, title="Puru meetup · sample event",
                                     venue="Demo venue", starts_at=timezone.now())
        call_command("prepare_judge_demo", stdout=StringIO())
        beach.refresh_from_db()
        self.assertEqual(beach.title, "New Brighton beach clean-up")
        self.assertLess(beach.ends_at, timezone.now())
        self.assertEqual(set(beach.enrollment_set.filter(attended=True).values_list("member_id", flat=True)),
                         {sam.pk, mia.pk})
        planting = Event.objects.get(title="Port Hills native planting")
        self.assertGreater(planting.starts_at, timezone.now())
        self.assertEqual(list(planting.enrollment_set.values_list("member_id", flat=True)), [sam.pk])
        Enrollment.objects.create(event=planting, member=mia)
        call_command("prepare_judge_demo", stdout=StringIO())
        self.assertEqual(Event.objects.count(), 2)
        self.assertEqual(planting.enrollment_set.count(), 2)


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

    def test_personal_qr_without_sticker_and_private_projection(self):
        from .models import MemberCard
        self.client.force_login(self.jo)
        self.assertContains(self.client.get(reverse("me")), reverse("qr_image"))
        with self.settings(PURU_PUBLIC_ORIGIN="https://puru.example"):
            image = self.client.get(reverse("qr_image"))
            self.assertEqual(image["Content-Type"], "image/png")
            self.assertTrue(image.content.startswith(b"\x89PNG"))
            self.assertEqual(self.client.get(reverse("qr_image")).content, image.content)
        card = MemberCard.objects.get(profile__user=self.jo)
        profile = card.profile
        profile.nickname = "Jo-public"
        profile.bio = "Jo-private"
        profile.share_name = True
        profile.save()
        url = reverse("member_card", args=[card.public_token])
        self.client.logout()
        response = self.client.get(url)
        self.assertContains(response, "Jo-public")
        self.assertNotContains(response, "Jo-private")
        self.assertFalse(Encounter.objects.exists())
        self.client.force_login(self.sam)
        scan = reverse("remember_card", args=[card.public_token])
        for _ in range(2):
            self.assertContains(self.client.post(scan, follow=True), "Saved.")
        self.assertEqual(Encounter.objects.filter(viewer=self.sam, subject=self.jo).count(), 1)

    def test_two_accounts_mutual_choice_then_real_invitation(self):
        from .models import AgainChoice, Invitation
        now = timezone.now()
        old = Event.objects.create(host=self.mia, title="Gallery", venue="Gallery", published=True,
                                   starts_at=now-timedelta(hours=2))
        upcoming = Event.objects.create(host=self.sam, title="Market", venue="Centre", published=True,
                                        starts_at=now+timedelta(days=7), capacity=2)
        for user in (self.sam,self.mia,self.jo):
            Enrollment.objects.create(event=old,member=user)
        Enrollment.objects.create(event=upcoming,member=self.sam)
        sam, mia, jo = Client(), Client(), Client()
        for browser, user in ((sam,self.sam),(mia,self.mia),(jo,self.jo)):
            browser.force_login(user)
        choose_mia = reverse("choose_again",args=[old.pk,self.mia.pk])
        attend = reverse("confirm_attendance", args=[old.pk])
        self.assertEqual(sam.post(choose_mia).status_code,404)
        self.assertEqual(sam.post(attend,{"attendee":[self.sam.pk]}).status_code,404)
        self.assertEqual(mia.post(attend,{"attendee":[self.sam.pk,self.mia.pk]}).status_code,302)
        self.assertEqual(jo.post(choose_mia).status_code,403)
        self.assertEqual(sam.post(reverse("choose_again",args=[old.pk,self.jo.pk])).status_code,404)
        self.assertContains(sam.post(choose_mia,follow=True),"Your private choice is saved")
        sam.post(choose_mia)
        self.assertEqual(AgainChoice.objects.count(),1)
        response = mia.get(reverse("event",args=[old.pk]))
        self.assertNotContains(response,"Your private choice is saved")
        self.assertNotContains(response,"Mutual Again")
        invite_url = reverse("invite",args=[upcoming.pk])
        self.assertEqual(sam.post(invite_url,{"recipient":self.mia.pk}).status_code,404)
        mia.post(reverse("choose_again",args=[old.pk,self.sam.pk]))
        self.assertContains(sam.get(reverse("event",args=[old.pk])),"Mutual Again")
        for _ in range(2):
            self.assertEqual(sam.post(invite_url,{"recipient":self.mia.pk}).status_code,302)
        inv = Invitation.objects.get()
        self.assertEqual(len(mia.get("/app/preview/index/").json()["invitations"]),1)
        self.assertContains(mia.get("/app/"),"Accept &amp; join")
        self.assertNotContains(jo.get("/my/plans/"),"Accept &amp; join")
        accept = reverse("answer_invite",args=[inv.pk,"accept"])
        self.assertEqual(jo.post(accept).status_code,404)
        Enrollment.objects.create(event=upcoming,member=self.jo)
        self.assertEqual(mia.post(accept).status_code,409)
        inv.refresh_from_db()
        self.assertEqual(inv.status,"pending")
        upcoming.enrollment_set.filter(member=self.jo).delete()
        for _ in range(2):
            self.assertEqual(mia.post(accept).status_code,302)
        self.assertEqual(upcoming.enrollment_set.count(),2)
        self.assertContains(mia.get(reverse("calendar"),{"month":timezone.localdate(upcoming.starts_at).strftime("%Y-%m")}),"Market")
        self.assertContains(sam.get(reverse("itinerary")),"Joined")
        self.assertFalse(mia.get("/app/preview/index/").json()["invitations"])

    def test_choices_in_different_events_stay_private_and_decline_preserves_seats(self):
        from .models import AgainChoice, Invitation
        from .relationships import matches_for
        now = timezone.now()
        first, second = [Event.objects.create(host=self.sam, title=name, venue="Park",
                         starts_at=now-timedelta(days=2), ends_at=now-timedelta(days=1),
                         published=True) for name in ["North walk","South walk"]]
        AgainChoice.objects.create(actor=self.sam,subject=self.mia,event=first)
        AgainChoice.objects.create(actor=self.mia,subject=self.sam,event=second)
        self.assertFalse(matches_for(self.sam).exists())
        upcoming = Event.objects.create(host=self.sam,title="Coffee",venue="Market",
                                        starts_at=now+timedelta(days=2),published=True)
        invite = Invitation.objects.create(event=upcoming,sender=self.sam,recipient=self.mia)
        self.client.force_login(self.mia)
        self.assertRedirects(self.client.post(reverse("answer_invite",args=[invite.pk,"decline"])),reverse("itinerary"))
        self.client.post(reverse("answer_invite",args=[invite.pk,"accept"]))
        invite.refresh_from_db()
        self.assertEqual(invite.status,"declined")
        self.assertFalse(upcoming.enrollment_set.exists())
