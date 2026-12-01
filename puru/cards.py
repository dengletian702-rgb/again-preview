from io import BytesIO

import qrcode
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .models import Encounter, MemberCard, Profile, Sticker


def display_fields(profile):
    if not profile:
        return {}
    return {"name": profile.nickname if profile.share_name else "",
            "bio": profile.bio if profile.share_bio else "",
            "avatar": bool(profile.share_avatar and profile.avatar_id)}


def member_card(token):
    return get_object_or_404(MemberCard.objects.select_related("profile"), public_token=token,
                             profile__user__is_active=True)


@login_required
@never_cache
def qr_image(request):
    profile, _ = Profile.objects.get_or_create(user=request.user, defaults={"nickname": request.user.username})
    card, _ = MemberCard.objects.get_or_create(profile=profile)
    path = reverse("member_card", args=[card.public_token])
    url = settings.PURU_PUBLIC_ORIGIN + path if settings.PURU_PUBLIC_ORIGIN else request.build_absolute_uri(path)
    image = qrcode.make(url, box_size=9, border=4)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return HttpResponse(stream.getvalue(), content_type="image/png")


@never_cache
def public_card(request, token):
    profile = member_card(token).profile
    sticker = Sticker.objects.filter(owner_id=profile.user_id, enabled=True).select_related("variant__artwork").first()
    remembered = request.user.is_authenticated and Encounter.objects.filter(viewer=request.user,
                                                                            subject_id=profile.user_id).exists()
    return render(request, "member_card.html", {"card": display_fields(profile), "sticker": sticker,
                  "token": token, "self_card": request.user.pk == profile.user_id, "remembered": remembered})


@login_required
@require_POST
def remember(request, token):
    profile = member_card(token).profile
    if request.user.pk == profile.user_id:
        return HttpResponseForbidden()
    Encounter.objects.get_or_create(viewer=request.user, subject_id=profile.user_id)
    return redirect("member_card", token=token)
