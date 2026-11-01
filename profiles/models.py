from django.conf import settings
from django.db import models
from django.utils import timezone


AVATAR_CHOICES = (
    [(f"avatars/portrait-{index:02}.webp", f"Photo portrait {index:02}") for index in range(1, 13)]
    + [
        (f"avatars/reference-profile-{index:02}.webp", f"Reference profile portrait {index:02}")
        for index in range(1, 4)
    ]
    + [
        (f"avatars/telugu-profile-{index:02}.webp", f"Telugu profile portrait {index:02}")
        for index in range(1, 25)
    ]
)


class Profile(models.Model):
    GENDER_CHOICES = [("Woman", "Woman"), ("Man", "Man"), ("Other", "Other")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=80)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    city = models.CharField(max_length=80)
    education = models.CharField(max_length=120, blank=True)
    profession = models.CharField(max_length=120, blank=True)
    interests = models.CharField(max_length=300, blank=True, help_text="Separate interests with commas.")
    about = models.TextField(max_length=600, blank=True)
    lifestyle_preferences = models.CharField(max_length=300, blank=True)
    languages = models.CharField(max_length=200, default="Telugu", help_text="Separate languages with commas.")
    avatar = models.CharField(max_length=40, choices=AVATAR_CHOICES, default="avatars/portrait-01.webp")
    photo = models.ImageField(upload_to="profile_photos/", blank=True)
    is_visible = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def age(self):
        today = timezone.localdate()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    @property
    def interest_list(self):
        return [interest.strip() for interest in self.interests.split(",") if interest.strip()]

    @property
    def completion_percentage(self):
        fields = (self.display_name, self.date_of_birth, self.gender, self.city, self.education,
                  self.profession, self.interests, self.about, self.lifestyle_preferences, self.languages)
        return round(sum(bool(value) for value in fields) / len(fields) * 100)

    def __str__(self):
        return self.display_name


class Interest(models.Model):
    STATUS_CHOICES = [("Pending", "Pending"), ("Accepted", "Accepted"), ("Declined", "Declined")]
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="sent_interests", on_delete=models.CASCADE)
    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="received_interests", on_delete=models.CASCADE)
    pair_key = models.CharField(max_length=42, editable=False)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="Pending")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["pair_key"], name="unique_interest_user_pair"),
            models.CheckConstraint(condition=~models.Q(sender=models.F("receiver")), name="interest_not_self"),
        ]

    def save(self, *args, **kwargs):
        if self.sender_id is None or self.receiver_id is None:
            raise ValueError("Both sender and receiver are required for an interest request.")
        lower_id, higher_id = sorted((self.sender_id, self.receiver_id))
        self.pair_key = f"{lower_id}:{higher_id}"
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"pair_key"}
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sender} → {self.receiver} ({self.status})"


class Conversation(models.Model):
    interest = models.OneToOneField(
        Interest,
        on_delete=models.CASCADE,
        related_name="conversation",
        limit_choices_to={"status": "Accepted"},
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]

    def save(self, *args, **kwargs):
        if self.interest_id is None or self.interest.status != "Accepted":
            raise ValueError("A conversation requires an accepted interest connection.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Conversation for interest {self.interest_id}"


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )
    body = models.CharField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "pk"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(body=""), name="message_body_not_empty"),
        ]

    def save(self, *args, **kwargs):
        self.body = self.body.strip()
        if not self.body:
            raise ValueError("Messages cannot be empty.")
        if self.conversation_id:
            interest = self.conversation.interest
            if self.sender_id not in (interest.sender_id, interest.receiver_id):
                raise ValueError("Only conversation participants can send messages.")
            if interest.status != "Accepted":
                raise ValueError("Messages require an accepted interest connection.")
        super().save(*args, **kwargs)
        Conversation.objects.filter(pk=self.conversation_id).update(updated_at=timezone.now())

    def __str__(self):
        return f"Message from {self.sender_id} in conversation {self.conversation_id}"


class Favourite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="favourites", on_delete=models.CASCADE)
    profile = models.ForeignKey(Profile, related_name="favourited_by", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "profile"], name="unique_profile_favourite")]


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="notifications", on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="caused_notifications",
                              on_delete=models.CASCADE, null=True, blank=True)
    message = models.CharField(max_length=200)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ProfileView(models.Model):
    profile = models.ForeignKey(Profile, related_name="view_records", on_delete=models.CASCADE)
    viewer = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="profile_views", on_delete=models.CASCADE)
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-viewed_at"]
