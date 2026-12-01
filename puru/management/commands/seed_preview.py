import math
import os
import secrets
from datetime import timedelta
from io import BytesIO
from PIL import Image, ImageDraw
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from puru.models import Asset, Enrollment, Event, Page, Profile, Sticker, Variant, claim_digest


def art(shape, colour):
    image = Image.new("RGBA", (360, 360))
    draw = ImageDraw.Draw(image)
    if shape == "Hana":
        points = []
        for step in range(721):
            theta = step * math.pi / 360
            radius = 115 + 29 * math.cos(theta * 5 - math.pi / 2)
            points.append((180 + radius * math.cos(theta), 180 + radius * math.sin(theta)))
        draw.polygon(points, fill=colour)
    else:
        draw.ellipse((40, 40, 320, 320), fill=colour)
    data = BytesIO()
    image.save(data, format="PNG")
    return ContentFile(data.getvalue(), name=f"sample-{shape.lower()}.png")


class Command(BaseCommand):
    help = "Create an explicitly labelled local sample event and two sticker designs on an empty site."

    @transaction.atomic
    def handle(self, **options):
        users = get_user_model()
        notes = settings.DATA / "local-demo.txt"
        if users.objects.exists() or notes.exists():
            raise CommandError("This command needs a new empty site. Existing accounts and credentials are preserved.")
        creds = []
        accounts = {}
        for username in ("sam-demo", "mia-demo", "puru-admin"):
            password = secrets.token_urlsafe(16)
            create = users.objects.create_superuser if username == "puru-admin" else users.objects.create_user
            user = create(username=username, password=password)
            accounts[username] = user
            creds.append(f"{username}   {password}")
            Profile.objects.create(user=user, nickname=username.split("-")[0].title(), share_name=True)
        variants = []
        for shape, colour, hex_colour in [("Hana", "Coral", "#fd846c"), ("Maru", "Blue", "#72baff")]:
            asset = Asset.objects.create(title=f"Sample {colour.lower()} {shape} sticker", image=art(shape, hex_colour))
            variants.append(Variant.objects.create(sku=f"SAMPLE-{shape.upper()}", shape=shape, colour=colour, artwork=asset))
        now = timezone.now()
        mia = accounts["mia-demo"]
        claimed = Sticker.objects.create(variant=variants[0], owner=mia, batch="Sample", claimed_at=now)
        code = secrets.token_urlsafe(16)
        new = Sticker.objects.create(variant=variants[1], batch="Sample", claim_hash=claim_digest(code))
        event = Event.objects.create(host=mia, title="Puru meetup · sample event", venue="Demo venue",
                                     starts_at=now-timedelta(hours=1), ends_at=now+timedelta(days=1),
                                     description="Try a sticker tap with two sample members.", published=True)
        for username in ("sam-demo", "mia-demo"):
            Enrollment.objects.create(member=accounts[username], event=event)
        Page.objects.create(slug="sticker-guide", title="How to use your sticker", published=True,
                            body="Tap a new sticker with your phone, sign in and enter the code from its packaging. "
                                 "When another member taps your sticker, they see the fields you choose in My Puru.")
        lines = ["仅供本机演示。以下账号互相独立。", *creds, "",
                 "本地预览 http://127.0.0.1:8766/",
                 "运营后台 http://127.0.0.1:8766/manage/", "",
                 "用 sam-demo 登录，在同一浏览器打开 Mia 的贴纸，再进入活动名单查看高亮。",
                 f"Mia 的已认领贴纸 http://127.0.0.1:8766/t/{claimed.public_token}/",
                 f"待认领蓝色圆贴 http://127.0.0.1:8766/t/{new.public_token}/",
                 f"蓝色圆贴一次性认领码 {code}", "",
                 "示例活动结束后，运营可在后台建立新场次或调整本场时间。"]
        with os.fdopen(os.open(notes, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write("\n".join(lines) + "\n")
        self.stdout.write(f"Sample event ready. Private local access details: {notes}")
