from calendar import Calendar
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO
from uuid import uuid4

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from PIL import Image, ImageOps

from . import relationships
from .models import Enrollment, Event, MemoryPin


def joined_plans(user):
    return Event.objects.filter(published=True, enrollment__member=user).order_by("starts_at")


@login_required
@never_cache
def itinerary(request):
    now = timezone.now()
    plans = joined_plans(request.user)
    return render(request, "itinerary.html", {"upcoming": plans.filter(starts_at__gte=now),
                                             "earlier": plans.filter(starts_at__lt=now).reverse(),
                                             "incoming": relationships.inbox(request.user),
                                             "sent": relationships.outgoing(request.user), "friends": relationships.matches_for(request.user)})


@login_required
@never_cache
def calendar_month(request):
    today = timezone.localdate()
    try:
        month = date.fromisoformat(request.GET.get("month", today.strftime("%Y-%m")) + "-01")
        before = month - timedelta(days=1)
        after = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
        weeks = Calendar().monthdatescalendar(month.year, month.month)
    except (ValueError, OverflowError):
        raise Http404
    by_day = defaultdict(list)
    for event in joined_plans(request.user).filter(starts_at__date__gte=month, starts_at__date__lt=after):
        by_day[timezone.localdate(event.starts_at)].append(event)
    cells = [[(day, by_day[day]) for day in week] for week in weeks]
    return render(request, "calendar.html", {"weeks": cells, "month": month, "before": before,
                                            "after": after, "today": today})


class PinForm(forms.ModelForm):
    class Meta:
        model = MemoryPin
        fields = ["caption", "photo", "companions"]
        widgets = {"caption": forms.Textarea(attrs={"rows": 2}),
                   "companions": forms.CheckboxSelectMultiple}

    def __init__(self, *args, event, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["companions"].queryset = get_user_model().objects.filter(
            enrollment__event=event, is_active=True).exclude(pk=owner.pk).select_related("profile")
        self.fields["companions"].label_from_instance = lambda u: getattr(u, "profile", None) or u.get_username()
        self.fields["photo"].widget = forms.FileInput(attrs={"accept": "image/*"})

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if "photo" not in self.files or not photo:
            return photo
        if photo.size > 12 * 1024 * 1024 or photo.image.width * photo.image.height > 28_000_000:
            raise forms.ValidationError("Choose a smaller photo (up to 12 MB and 28 megapixels).")
        picture = ImageOps.exif_transpose(Image.open(photo))
        picture.thumbnail((1800, 1800))
        buffer = BytesIO()
        picture.convert("RGB").save(buffer, "JPEG", quality=86)
        return ContentFile(buffer.getvalue(), name=f"{uuid4().hex}.jpg")


@login_required
@never_cache
def wall(request):
    pins = MemoryPin.objects.filter(owner=request.user).select_related("event").prefetch_related(
        "companions__profile").order_by("-event__starts_at")
    eligible = joined_plans(request.user).filter(starts_at__lte=timezone.now()).exclude(pk__in=pins.values("event_id"))
    return render(request, "wall.html", {"pins": pins, "eligible": eligible})


@login_required
@never_cache
@transaction.atomic
def pin_event(request, pk):
    event = get_object_or_404(joined_plans(request.user), pk=pk, starts_at__lte=timezone.now())
    pin = MemoryPin.objects.filter(owner=request.user, event=event).first() or MemoryPin(owner=request.user, event=event)
    form = PinForm(request.POST if request.method == "POST" else None, request.FILES,
                   instance=pin, event=event, owner=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("wall")
    return render(request, "pin_form.html", {"form": form, "event": event})


@login_required
@never_cache
def pin_photo(request, pk):
    pin = get_object_or_404(MemoryPin, pk=pk, owner=request.user)
    if not pin.photo:
        raise Http404
    return FileResponse(pin.photo.open("rb"), content_type="image/jpeg")


class PlanForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["title", "venue", "starts_at", "capacity", "description"]
        widgets = {"starts_at": forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})}

    def clean_starts_at(self):
        start = self.cleaned_data["starts_at"]
        if start <= timezone.now():
            raise forms.ValidationError("Choose a future date and time.")
        return start


@login_required
@transaction.atomic
def post_plan(request):
    initial = {}
    if request.GET.get("again"):
        key = request.GET["again"]
        if not key.isascii() or not key.isdecimal() or len(key) > 18:
            raise Http404
        pin = get_object_or_404(MemoryPin, pk=key, owner=request.user)
        initial = {"title": pin.event.title, "venue": pin.event.venue, "capacity": pin.event.capacity}
    form = PlanForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        event = form.save(commit=False)
        event.host = request.user
        event.published = True
        event.save()
        Enrollment.objects.create(event=event, member=request.user)
        return redirect("event", pk=event.pk)
    return render(request, "post_plan.html", {"form": form})
