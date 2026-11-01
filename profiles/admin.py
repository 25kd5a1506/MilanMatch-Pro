from django.contrib import admin
from .models import Favourite, Interest, Notification, Profile, ProfileView

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "city", "languages", "education", "profession", "user")
    search_fields = ("display_name", "city", "languages", "education", "profession")

@admin.register(Interest)
class InterestAdmin(admin.ModelAdmin):
    list_display = ("sender", "receiver", "status", "created_at")
    list_filter = ("status",)

admin.site.register(Favourite)
admin.site.register(Notification)
admin.site.register(ProfileView)
