from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import EmailOrUsernameAuthenticationForm

urlpatterns = [
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="login.html",
            authentication_form=EmailOrUsernameAuthenticationForm,
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/edit/", views.edit_profile, name="edit_profile"),
    path("profile/<int:user_id>/", views.profile_detail, name="profile_detail"),
    path("search/", views.search_profiles, name="search_profiles"),
    path("interest/send/<int:user_id>/", views.send_interest, name="send_interest"),
    path("interest/<int:interest_id>/<str:action>/", views.update_interest, name="update_interest"),
    path("requests/received/", views.request_list, {"kind": "received"}, name="received_requests"),
    path("requests/sent/", views.request_list, {"kind": "sent"}, name="sent_requests"),
    path("requests/accepted/", views.request_list, {"kind": "accepted"}, name="accepted_requests"),
    path("messages/", views.conversations, name="conversations"),
    path("messages/<int:user_id>/", views.conversation_detail, name="conversation_detail"),
    path("favourites/", views.favourites, name="favourites"),
    path("favourites/<int:profile_id>/toggle/", views.toggle_favourite, name="toggle_favourite"),
    path("notifications/", views.notifications, name="notifications"),
]
