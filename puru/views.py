from django import forms
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.cache import cache
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseForbidden, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.conf import settings
from django.middleware.csrf import get_token
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from . import cards, relationships
from .models import AgainChoice, Asset, Encounter, Enrollment, Event, Page, PreviewBlock, Profile, Sticker, Variant, claim_digest


def home(request):
    return render(request, "home.html", {"events": Event.objects.filter(published=True).order_by("starts_at"),
                                        "incoming": relationships.inbox(request.user) if request.user.is_authenticated else [],
                                        "pages": Page.objects.filter(published=True).order_by("title")})


def register(request):
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            Profile.objects.create(user=user, nickname=user.username)
        login(request, user)
        dest = request.GET.get("next", "")
        return redirect(dest if url_has_allowed_host_and_scheme(dest, {request.get_host()}) else "me")
    return render(request, "form.html", {"form": form, "heading": "Create account"})


class ProfileForm(forms.ModelForm):
    portrait = forms.ImageField(required=False, label="Avatar image")

    class Meta:
        model = Profile
        fields = ["nickname", "bio", "share_name", "share_bio", "share_avatar"]


@login_required
@never_cache
def me(request):
    profile, _ = Profile.objects.get_or_create(user=request.user, defaults={"nickname": request.user.username})
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile)
    else:
        form = ProfileForm(instance=profile)
    if request.method == "POST" and form.is_valid():
        if portrait := form.cleaned_data["portrait"]:
            profile.avatar = Asset.objects.create(title=f"Member {profile.pk} avatar", image=portrait)
        form.save()
        return redirect("me")
    return render(request, "me.html", {"form": form, "stickers": Sticker.objects.filter(owner=request.user)
                                      .select_related("variant__artwork")})


def active_sticker(token):
    return get_object_or_404(Sticker.objects.select_related("owner", "variant__artwork"), public_token=token,
                             enabled=True)


def common_events(viewer, subject):
    now = timezone.now()
    return Event.objects.filter(enrollment__member=viewer, published=True, starts_at__lte=now,
                                ends_at__gt=now).filter(enrollment__member=subject).order_by("starts_at")


@never_cache
def tag(request, token, recorded=False):
    sticker = active_sticker(token)
    if sticker.owner_id and not sticker.owner.is_active:
        raise Http404
    profile = Profile.objects.filter(user_id=sticker.owner_id).first()
    shared = common_events(request.user, sticker.owner_id) if recorded else []
    public = cards.display_fields(profile)
    return render(request, "tag.html", {"sticker": sticker, "card": public, "shared": shared, "recorded": recorded})


@login_required
@require_POST
@transaction.atomic
def claim(request, token):
    sticker = active_sticker(token)
    if sticker.owner_id == request.user.pk:
        return redirect("me")
    attempts = f"claim-{request.user.pk}"
    if cache.get(attempts, 0) >= 12:
        return render(request, "notice.html", {"notice": "Too many attempts. Try again in a few minutes."}, status=429)
    count = Sticker.objects.filter(pk=sticker.pk, enabled=True, owner__isnull=True,
                                   claim_hash=claim_digest(request.POST.get("code", ""))).update(
                                       owner=request.user, claimed_at=timezone.now(), claim_hash="")
    if not count:
        cache.add(attempts, 0, 300)
        cache.incr(attempts)
        return render(request, "notice.html", {"notice": "This sticker could not be claimed. Check its claim code and status."}, status=409)
    return redirect("me")


@login_required
@require_POST
@transaction.atomic
def encounter(request, token):
    sticker = active_sticker(token)
    if not sticker.owner_id or not sticker.owner.is_active or sticker.owner_id == request.user.pk:
        return HttpResponseForbidden()
    Encounter.objects.get_or_create(viewer=request.user, subject_id=sticker.owner_id)
    return redirect("tag_done", token=token)


@login_required
@never_cache
def tag_done(request, token):
    sticker = active_sticker(token)
    get_object_or_404(Encounter, viewer=request.user, subject_id=sticker.owner_id)
    return tag(request, token, recorded=True)


@never_cache
def event_detail(request, pk):
    event = get_object_or_404(Event, published=True, pk=pk)
    enrolled = request.user.is_authenticated and event.enrollment_set.filter(member=request.user).exists()
    people = []
    now = timezone.now()
    started = event.starts_at < now
    finished = bool(event.ends_at and event.ends_at <= now)
    host_check = started and event.host_id == request.user.pk
    friends = relationships.matches_for(request.user) if enrolled else Profile.objects.none()
    if enrolled or host_check:
        marked = set(Encounter.objects.filter(viewer=request.user, subject__enrollment__event=event).values_list("subject_id", flat=True))
        matched = set(friends.values_list("user_id", flat=True))
        saved = set(AgainChoice.objects.filter(actor=request.user, event=event).values_list("subject_id", flat=True))
        can_choose = finished and event.enrollment_set.filter(member=request.user, attended=True).exists()
        for entry in event.enrollment_set.filter(member__is_active=True).select_related("member__profile"):
            profile = getattr(entry.member, "profile", None)
            people.append({"label": profile.nickname if profile else "Participant", "id": entry.member_id,
                           "marked": entry.member_id in marked, "avatar": bool(profile and profile.avatar_id),
                           "attended": entry.attended, "choose": can_choose and entry.attended and entry.member_id != request.user.pk,
                           "saved": entry.member_id in saved, "matched": entry.member_id in matched})
    invitees = friends.exclude(user_id__in=event.enrollment_set.values("member_id")).exclude(
        user_id__in=event.invitation_set.filter(sender_id=request.user.pk).values("recipient_id")) if enrolled and not started else []
    return render(request, "event.html", {"event": event, "enrolled": enrolled, "people": people,
                  "started": started, "host_check": host_check, "finished": finished, "invitees": invitees,
                  "sent": relationships.outgoing(request.user).filter(event=event) if enrolled else []})



@login_required
@require_POST
@transaction.atomic
def join(request, pk):
    event = get_object_or_404(Event, published=True, pk=pk)
    if not relationships.enroll(event, request.user):
        return relationships.conflict(request, "Registration has closed.")
    return redirect("event", pk=pk)


def content_page(request, language, slug):
    return render(request, "page.html", {"page": get_object_or_404(Page, slug=slug, language=language, published=True)})


@never_cache
def artwork(request, kind, pk):
    if kind == "variant":
        asset = get_object_or_404(Variant, pk=pk).artwork
    elif kind == "page":
        asset = get_object_or_404(Page, pk=pk, published=True).artwork
    elif kind == "event":
        asset = get_object_or_404(Event, pk=pk, published=True).cover
    elif kind == "block":
        asset = get_object_or_404(PreviewBlock, pk=pk, published=True).artwork
    else:
        raise Http404
    return image_response(asset)


def image_response(asset):
    if not asset or not asset.image:
        raise Http404
    # Use the verified raster format, independent of the uploaded filename.
    from PIL import Image
    stream = asset.image.open("rb")
    mime = Image.MIME.get(Image.open(stream).format)
    if not mime or mime not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
        stream.close()
        raise Http404
    stream.seek(0)
    return FileResponse(stream, content_type=mime)


@never_cache
def card_avatar(request, token):
    profile = cards.member_card(token).profile
    if not profile.share_avatar:
        raise Http404
    return image_response(profile.avatar)


@never_cache
def public_avatar(request, token):
    sticker = active_sticker(token)
    profile = get_object_or_404(Profile, user_id=sticker.owner_id, user__is_active=True, share_avatar=True)
    return image_response(profile.avatar)


@login_required
@never_cache
def roster_avatar(request, pk, member_pk):
    event = get_object_or_404(Event, pk=pk, published=True, enrollment__member=request.user)
    get_object_or_404(Enrollment, event=event, member_id=member_pk)
    return image_response(get_object_or_404(Profile, user_id=member_pk).avatar)


def preview(request, page="index"):
    if page not in dict(PreviewBlock.pages):
        raise Http404
    html = (settings.BASE / f"{page}.html").read_text()
    # The repository unpacks its own page after password entry. Load the integration
    # in that document, leaving the password and plaintext in the original tab.
    marker = "document.write(out)"
    bridge = r'''document.write(out.replace(/<\/body>/i, '<script src="/static/puru/preview.js" defer><\/script></body>'))'''
    return HttpResponse(html.replace(marker, bridge, 1))


@never_cache
def preview_data(request, page):
    if page not in dict(PreviewBlock.pages):
        raise Http404
    resources = []
    for block in PreviewBlock.objects.filter(page=page, published=True, language=request.GET.get("lang", "en")):
        resources.append({"selector": block.selector, "text": block.text, "id": block.pk,
                          "image": reverse("art", args=("block", block.pk)) if block.artwork_id else ""})
    plans = {}
    joined_ids = set(Enrollment.objects.filter(member=request.user).values_list("event_id", flat=True)) if request.user.is_authenticated else set()
    for event in Event.objects.filter(published=True).annotate(going=Count("enrollment")):
        plans[event.preview_key or f"event-{event.pk}"] = {"url": reverse("event", args=[event.pk]), "title": event.title,
                                    "venue": event.venue, "category": event.category, "extra": not event.preview_key,
                                    "localDate": timezone.localdate(event.starts_at).isoformat(),
                                    "joined": event.pk in joined_ids, "joinUrl": reverse("join", args=[event.pk]), "going": event.going,
                                    "starts": event.starts_at.isoformat(), "capacity": event.capacity,
                                    "image": reverse("art", args=("event",event.pk)) if event.cover_id else ""}
    incoming = []
    if request.user.is_authenticated and page == "index":
        for inv in relationships.inbox(request.user):
            incoming.append({"sender": str(getattr(inv.sender,"profile","A member")), "title": inv.event.title,
                             "starts": inv.event.starts_at.isoformat(), "url": reverse("itinerary") + "#invitations"})
    return JsonResponse({"invitations": incoming, "plans": plans, "blocks": resources, "member": request.user.is_authenticated,
                         "username": request.user.get_username(),
                         "csrf": get_token(request) if request.user.is_authenticated else None,
                         "editor": request.user.is_staff and request.user.has_perm("puru.add_previewblock")})
