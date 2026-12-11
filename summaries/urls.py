from django.urls import path
from . import views

app_name = "summaries"
urlpatterns = [
    path("", views.summarize, name="create"),
    path("follow-ups/accept/", views.accept_follow_up, name="accept_follow_up"),
]
