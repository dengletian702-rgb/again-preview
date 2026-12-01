from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from puru.models import Enrollment, Event


class Command(BaseCommand):
    help = "Prepare the two environmental plans for the local Sam and Mia demo."

    @transaction.atomic
    def handle(self, **options):
        users = get_user_model().objects
        try:
            sam = users.get(username="sam-demo")
            mia = users.get(username="mia-demo")
        except users.model.DoesNotExist as exc:
            raise CommandError("The demo needs sam-demo and mia-demo. On an empty demo site run seed_preview.") from exc

        today = timezone.localdate()
        sunday = today + timedelta(days=(6 - today.weekday()) % 7 or 7)
        beach_start = timezone.make_aware(datetime.combine(today - timedelta(days=1), time(9)))
        planting_start = timezone.make_aware(datetime.combine(sunday, time(10)))
        beach_title = "New Brighton beach clean-up"
        beach_fields = dict(category="Give back", venue="New Brighton Pier", published=True,
                            starts_at=beach_start, ends_at=beach_start + timedelta(hours=2),
                            description="Judge demo: Sam and Mia met while collecting litter along the beach.")
        # Upgrade only the original seed's placeholder, keeping its roster and links.
        if not Event.objects.filter(host=mia, title=beach_title).exists():
            Event.objects.filter(host=mia, title="Puru meetup · sample event", venue="Demo venue",
                                 preview_key__isnull=True).update(title=beach_title, **beach_fields)
        beach, _ = Event.objects.get_or_create(host=mia, title=beach_title, defaults=beach_fields)
        for member in (sam, mia):
            Enrollment.objects.update_or_create(event=beach, member=member, defaults={"attended": True})
        planting, _ = Event.objects.get_or_create(
            host=sam, title="Port Hills native planting", defaults=dict(
                category="Give back", venue="Victoria Park, Summit Road", capacity=6, published=True,
                starts_at=planting_start, ends_at=planting_start + timedelta(hours=2),
                description="Judge demo: meet at Victoria Park to plant native seedlings together."))
        Enrollment.objects.get_or_create(event=planting, member=sam)
        self.stdout.write(f"{beach.title}: /events/{beach.pk}/\n{planting.title}: /events/{planting.pk}/")
        if planting.starts_at <= timezone.now():
            self.stdout.write("For a new round, prepare a future planting session. Existing bookings are retained.")
