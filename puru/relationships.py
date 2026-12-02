from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import AgainChoice, Enrollment, Event, Invitation, Profile


def matches_for(user):
    reverse_choice = AgainChoice.objects.filter(
        event_id=OuterRef("event_id"), actor_id=OuterRef("subject_id"), subject=user)
    paired = AgainChoice.objects.filter(actor=user).filter(Exists(reverse_choice))
    return Profile.objects.filter(user_id__in=paired.values("subject_id"), user__is_active=True).order_by("nickname")


def inbox(user):
    return Invitation.objects.filter(recipient=user, sender__is_active=True, status=Invitation.Status.PENDING,
                                     event__published=True, event__starts_at__gt=timezone.now()
                                     ).select_related("sender__profile", "event").order_by("event__starts_at")


def outgoing(user):
    return Invitation.objects.filter(sender=user, event__published=True).select_related(
        "recipient__profile", "event").order_by("-pk")


def conflict(request, message):
    return render(request, "notice.html", {"notice": message}, status=409)


@login_required
@require_POST
@transaction.atomic
def confirm_attendance(request, pk):
    now = timezone.now()
    event = get_object_or_404(Event, pk=pk, published=True, host=request.user, starts_at__lt=now)
    ids = request.POST.getlist("attendee")
    if any(not value.isascii() or not value.isdecimal() or len(value) > 18 for value in ids):
        return HttpResponseForbidden()
    selected = set(map(int, ids))
    if not selected or not selected.issubset(event.enrollment_set.values_list("member_id", flat=True)):
        return conflict(request, "Choose at least one registered participant who attended.")
    if not event.ends_at or event.ends_at > now:
        event.ends_at = now
        event.save(update_fields=["ends_at"])
    event.enrollment_set.filter(member_id__in=selected).update(attended=True)
    return redirect("event", pk=pk)


@login_required
@require_POST
@transaction.atomic
def choose_again(request, pk, member_pk):
    event = get_object_or_404(Event, pk=pk, published=True, ends_at__lte=timezone.now())
    attendees = event.enrollment_set.filter(attended=True, member__is_active=True)
    if member_pk == request.user.pk or not attendees.filter(member=request.user).exists():
        return HttpResponseForbidden()
    get_object_or_404(attendees, member_id=member_pk)
    Profile.objects.get_or_create(user=request.user, defaults={"nickname": request.user.get_username()})
    AgainChoice.objects.get_or_create(event=event, actor=request.user, subject_id=member_pk)
    return redirect("event", pk=pk)


@login_required
@require_POST
@transaction.atomic
def invite(request, pk):
    event = get_object_or_404(Event, pk=pk, published=True, enrollment__member=request.user)
    target = request.POST.get("recipient", "")
    if not target.isascii() or not target.isdecimal() or len(target) > 18:
        return HttpResponseForbidden()
    friend = get_object_or_404(matches_for(request.user), user_id=int(target))
    if event.starts_at <= timezone.now():
        return conflict(request, "This plan has already started.")
    if event.enrollment_set.filter(member_id=friend.user_id).exists():
        return conflict(request, "This person is already going.")
    if event.enrollment_set.count() >= event.capacity:
        return conflict(request, "This plan is full.")
    Invitation.objects.get_or_create(event=event, sender=request.user, recipient_id=friend.user_id)
    return redirect("itinerary")


def enroll(event, user):
    # Both callers hold an IMMEDIATE transaction, including the capacity check.
    if not event.enrollment_set.filter(member=user).exists():
        if (event.ends_at or event.starts_at) <= timezone.now() or event.enrollment_set.count() >= event.capacity:
            return False
        Enrollment.objects.create(event=event, member=user)
    Invitation.objects.filter(event=event, recipient=user, status=Invitation.Status.PENDING).update(
        status=Invitation.Status.JOINED)
    return True


@login_required
@require_POST
@transaction.atomic
def answer(request, invitation_pk, decision):
    invitation = get_object_or_404(Invitation.objects.select_related("event"), pk=invitation_pk,
                                   recipient=request.user, event__published=True)
    if decision not in {"accept", "decline"}:
        return HttpResponseForbidden()
    if invitation.status != Invitation.Status.PENDING:
        return redirect("itinerary")
    if decision == "decline":
        invitation.status = Invitation.Status.DECLINED
        invitation.save(update_fields=["status"])
    elif invitation.event.starts_at <= timezone.now() or not enroll(invitation.event, request.user):
        return conflict(request, "This plan has started or is full. You haven’t been added.")
    return redirect("itinerary")
