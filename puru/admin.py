import secrets
from django.contrib import admin, messages
from .models import Asset, Enrollment, Event, Page, PreviewBlock, Profile, Sticker, Variant, claim_digest

admin.site.site_header = "Puru resource management"
admin.site.register([Asset, Variant, Profile])


@admin.register(Sticker)
class StickerAdmin(admin.ModelAdmin):
    list_display = ("id", "variant", "batch", "owner", "enabled")
    list_filter = ("enabled", "variant", "batch")
    readonly_fields = ("public_token", "owner", "claimed_at")
    fields = ("variant", "batch", "enabled", "public_token", "owner", "claimed_at")

    def save_model(self, request, obj, form, change):
        if not change:
            code = secrets.token_urlsafe(16)
            obj.claim_hash = claim_digest(code)
        super().save_model(request, obj, form, change)
        if not change:
            self.message_user(request, f"Write /t/{obj.public_token}/ to the tag on your site's HTTPS domain. "
                              f"Give the owner this separate one-time claim code: {code}", messages.SUCCESS)


class MembersInline(admin.TabularInline):
    model = Enrollment
    extra = 0


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "venue", "starts_at", "published")
    list_filter = ("published",)
    inlines = [MembersInline]


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "language", "published")
    list_filter = ("language", "published")


@admin.register(PreviewBlock)
class PreviewBlockAdmin(admin.ModelAdmin):
    list_display = ("page", "language", "selector", "published")
    list_filter = ("page", "language", "published")
