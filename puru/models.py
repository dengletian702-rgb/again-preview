import secrets
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.crypto import salted_hmac

User = settings.AUTH_USER_MODEL


def token():
    return secrets.token_urlsafe(18)


def claim_digest(code):
    return salted_hmac("puru.sticker.claim", code.strip(), algorithm="sha256").hexdigest()


class Asset(models.Model):
    title = models.CharField(max_length=120)
    image = models.ImageField(upload_to="art/%Y/%m")

    def __str__(self):
        return self.title


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    nickname = models.CharField(max_length=80)
    avatar = models.ForeignKey(Asset, blank=True, null=True, on_delete=models.SET_NULL)
    bio = models.CharField(max_length=220, blank=True)
    share_name = models.BooleanField(default=False)
    share_avatar = models.BooleanField(default=False)
    share_bio = models.BooleanField(default=False)

    def __str__(self):
        return self.nickname


class Variant(models.Model):
    sku = models.CharField(max_length=60, unique=True)
    shape = models.CharField(max_length=80)
    colour = models.CharField(max_length=80)
    artwork = models.ForeignKey(Asset, on_delete=models.PROTECT)

    def __str__(self):
        return f"{self.shape} · {self.colour}"


class Sticker(models.Model):
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT)
    batch = models.CharField(max_length=80)
    public_token = models.CharField(max_length=64, unique=True, default=token, editable=False)
    claim_hash = models.CharField(max_length=64, blank=True, editable=False)
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.PROTECT, editable=False)
    claimed_at = models.DateTimeField(null=True, editable=False)
    enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.variant} #{self.pk}"


class Event(models.Model):
    preview_key = models.SlugField(blank=True, null=True, unique=True)
    category = models.CharField(max_length=80, blank=True)
    title = models.CharField(max_length=140)
    host = models.ForeignKey(User, on_delete=models.PROTECT)
    venue = models.CharField(max_length=180)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    capacity = models.PositiveIntegerField(default=20)
    description = models.TextField(blank=True)
    published = models.BooleanField(default=False)
    cover = models.ForeignKey(Asset, blank=True, null=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="event_valid_period"),
            models.CheckConstraint(condition=Q(capacity__gt=0), name="event_positive_capacity"),
        ]

    def __str__(self):
        return self.title


class Enrollment(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    member = models.ForeignKey(User, on_delete=models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)
    attended = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "member"], name="one_event_member")]

    def __str__(self):
        return f"{self.event} · {self.member}"


class Encounter(models.Model):
    viewer = models.ForeignKey(User, related_name="+", on_delete=models.CASCADE)
    subject = models.ForeignKey(User, related_name="+", on_delete=models.CASCADE)
    marked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["viewer", "subject"], name="one_viewer_subject"),
            models.CheckConstraint(condition=~Q(viewer=F("subject")), name="mark_other_member"),
        ]


class Page(models.Model):
    slug = models.SlugField(max_length=80)
    language = models.CharField(max_length=12, default="en")
    title = models.CharField(max_length=160)
    body = models.TextField()
    artwork = models.ForeignKey(Asset, blank=True, null=True, on_delete=models.SET_NULL)
    published = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["slug", "language"], name="one_page_translation")]

    def __str__(self):
        return f"{self.title} ({self.language})"


class PreviewBlock(models.Model):
    pages = [(name, name) for name in ("index", "plans", "how", "puru", "about", "rules")]
    page = models.CharField(max_length=10, choices=pages)
    language = models.CharField(max_length=12, default="en")
    selector = models.CharField(max_length=600, help_text="Use Edit page content on the unlocked preview to select a block.")
    text = models.TextField(blank=True)
    artwork = models.ForeignKey(Asset, blank=True, null=True, on_delete=models.SET_NULL)
    published = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["page", "language", "selector"], name="one_preview_block")]

    def __str__(self):
        return f"{self.page} ({self.language}) · {self.text[:50] or self.selector}"


class MemoryPin(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.PROTECT)
    caption = models.CharField(max_length=350, blank=True)
    photo = models.ImageField(upload_to="private/pins/%Y/%m", blank=True)
    companions = models.ManyToManyField(User, related_name="+", blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "event"], name="one_personal_event_pin")]


class MemberCard(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE)
    public_token = models.CharField(max_length=64, unique=True, default=token, editable=False)


class AgainChoice(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    subject = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "actor", "subject"], name="one_again_choice"),
            models.CheckConstraint(condition=~Q(actor=F("subject")), name="again_other_person"),
        ]


class Invitation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Invited"
        JOINED = "joined", "Joined"
        DECLINED = "declined", "Declined"

    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "sender", "recipient"], name="one_plan_invitation"),
            models.CheckConstraint(condition=~Q(sender=F("recipient")), name="invite_other_person"),
        ]
