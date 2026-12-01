from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from . import journal, views

urlpatterns = [
    path("", views.preview),
    path("<slug:page>.html", views.preview, name="preview"),
    path("app/", views.home, name="home"),
    path("app/preview/<slug:page>/", views.preview_data, name="preview_data"),
    path("manage/", admin.site.urls),
    path("login/", auth.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("my/plans/", journal.itinerary, name="itinerary"),
    path("my/calendar/", journal.calendar_month, name="calendar"),
    path("my/footprints/", journal.wall, name="wall"),
    path("my/footprints/<int:pk>/photo/", journal.pin_photo, name="pin_photo"),
    path("events/<int:pk>/pin/", journal.pin_event, name="pin"),
    path("events/new/", journal.post_plan, name="post_plan"),
    path("me/", views.me, name="me"),
    path("t/<slug:token>/", views.tag, name="tag"),
    path("t/<slug:token>/claim/", views.claim, name="claim"),
    path("t/<slug:token>/tap/", views.encounter, name="encounter"),
    path("t/<slug:token>/card/", views.tag_done, name="tag_done"),
    path("events/<int:pk>/", views.event_detail, name="event"),
    path("events/<int:pk>/join/", views.join, name="join"),
    path("p/<slug:language>/<slug:slug>/", views.content_page, name="page"),
    path("art/<slug:kind>/<int:pk>/", views.artwork, name="art"),
    path("t/<slug:token>/avatar/", views.public_avatar, name="avatar"),
    path("events/<int:pk>/avatar/<int:member_pk>/", views.roster_avatar, name="roster_avatar"),
]
