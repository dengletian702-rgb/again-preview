from datetime import datetime
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.db import transaction
from puru.models import Event

# Identifiers, labels and capacities from the unlocked Dec 5–6 prototype.
# The sample counters do not identify real members and are not imported.
PLANS = [
    ("rapaki", "Rapaki Track, up and back", "Outdoors", "Rapaki Rd car park, Huntsbury", 5, 8, 30, 6),
    ("market", "Farmers' market, then coffee", "Food", "Riccarton House, Riccarton", 5, 9, 30, 5),
    ("games", "Board games on the grass", "Games", "North Hagley Park, by the lake", 5, 14, 0, 8),
    ("sumner", "Sunset at Sumner, fish and chips after", "Food", "Cave Rock, Sumner", 5, 18, 30, 6),
    ("cleanup", "Beach clean-up at the pier", "Give back", "New Brighton Pier", 6, 9, 0, 10),
    ("godley", "Godley Head loop to Boulder Bay", "Outdoors", "Taylors Mistake car park", 6, 10, 0, 6),
    ("riccarton", "Sunday market lunch crawl", "Food", "Riccarton Park, Racecourse Rd", 6, 11, 0, 6),
    ("planting", "Planting day on the Port Hills", "Give back", "Victoria Park, Summit Road", 6, 14, 0, 12),
]


class Command(BaseCommand):
    help = "Import the eight preview plans with a local operational owner."

    def add_arguments(self, parser):
        parser.add_argument("--owner", required=True)

    @transaction.atomic
    def handle(self, owner, **options):
        account = get_user_model().objects.filter(username=owner).first()
        if not account:
            raise CommandError("Unknown owner")
        for key, title, category, venue, day, hour, minute, capacity in PLANS:
            Event.objects.get_or_create(preview_key=key, defaults=dict(host=account, title=title, venue=venue,
                category=category, starts_at=timezone.make_aware(datetime(2026, 12, day, hour, minute)),
                capacity=capacity, published=True))
        self.stdout.write("Eight preview keys checked.")
