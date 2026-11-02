import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.conf import settings
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import MessageForm, ProfileForm, RegistrationForm
from .matching import compatibility
from .models import Conversation, Favourite, Interest, Message, Notification, Profile, ProfileView


logger = logging.getLogger(__name__)


def _set_request_statuses(profiles, user):
    profile_user_ids = [profile.user_id for profile in profiles]
    if not profile_user_ids:
        return
    requests_by_member = {}
    requests = Interest.objects.filter(
        Q(sender=user, receiver_id__in=profile_user_ids)
        | Q(receiver=user, sender_id__in=profile_user_ids)
    ).only("sender_id", "receiver_id", "status")
    for interest in requests:
        if interest.sender_id == user.id:
            member_id = interest.receiver_id
            status = interest.status
        else:
            member_id = interest.sender_id
            status = "Interest Received" if interest.status == "Pending" else interest.status
        requests_by_member[member_id] = status
    for profile in profiles:
        profile.request_status = requests_by_member.get(profile.user_id, "")


def _wants_json(request):
    return (
        "application/json" in request.headers.get("Accept", "")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    )


def _fictional_profiles(queryset):
    if settings.PUBLIC_DEMO_MODE:
        return queryset.filter(user__username__startswith="sample_")
    return queryset


def home(request):
    featured = _fictional_profiles(
        Profile.objects.filter(is_visible=True).select_related("user")
    )[:6]
    return render(request, "home.html", {"featured": featured})


def register(request):
    if settings.PUBLIC_DEMO_MODE:
        messages.info(request, "Registration is disabled for this fictional demonstration.")
        return redirect("login")
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                Profile.objects.create(
                    user=user,
                    display_name=form.cleaned_data["display_name"],
                    date_of_birth=form.cleaned_data["date_of_birth"],
                    gender=form.cleaned_data["gender"],
                    city="",
                    avatar={
                        "Woman": "avatars/portrait-01.webp",
                        "Man": "avatars/portrait-02.webp",
                        "Other": "avatars/portrait-12.webp",
                    }[form.cleaned_data["gender"]],
                )
            login(request, user)
            messages.success(request, "Account created. Add your profile to start discovering members.")
            return redirect("edit_profile")
    else:
        form = RegistrationForm()
    registration_fields = [
        form[name]
        for name in (
            "display_name", "email", "username", "password1", "password2", "gender", "date_of_birth"
        )
    ]
    return render(
        request,
        "register.html",
        {"form": form, "registration_fields": registration_fields},
    )


@login_required
def dashboard(request):
    profile = Profile.objects.filter(user=request.user).first()
    incoming = Interest.objects.filter(
        receiver=request.user, status="Pending"
    ).select_related("sender", "sender__profile")
    outgoing = Interest.objects.filter(
        sender=request.user, status="Pending"
    ).select_related("receiver", "receiver__profile")
    incoming_count = incoming.count()
    outgoing_count = outgoing.count()
    accepted_count = Interest.objects.filter(
        Q(sender=request.user) | Q(receiver=request.user), status="Accepted"
    ).count()
    unread_count = Message.objects.filter(read_at__isnull=True).filter(
        Q(conversation__interest__sender=request.user)
        | Q(conversation__interest__receiver=request.user)
    ).exclude(sender=request.user).count()
    recommendations = []
    if profile:
        candidates = _fictional_profiles(
            Profile.objects.filter(is_visible=True).exclude(user=request.user).select_related("user")
        )
        for candidate in candidates:
            candidate.match = compatibility(profile, candidate)
        recommendations = sorted(candidates, key=lambda item: item.match["score"], reverse=True)[:3]
        _set_request_statuses(recommendations, request.user)
    top_match = recommendations[0] if recommendations else None
    return render(request, "dashboard.html", {
        "profile": profile,
        "incoming": incoming[:4],
        "outgoing": outgoing[:4],
        "accepted_count": accepted_count,
        "incoming_count": incoming_count,
        "outgoing_count": outgoing_count,
        "suggestion_count": _fictional_profiles(
            Profile.objects.filter(is_visible=True).exclude(user=request.user)
        ).count(),
        "recommendations": recommendations,
        "top_match": top_match,
        "unread_count": request.user.notifications.filter(is_read=False).count(),
        "unread_message_count": unread_count,
        "profile_views": ProfileView.objects.filter(profile=profile).count() if profile else 0,
    })


@login_required
def edit_profile(request):
    if settings.PUBLIC_DEMO_MODE:
        messages.info(request, "Fictional sample profiles are read-only in this public demonstration.")
        return redirect("dashboard")
    profile = Profile.objects.filter(user=request.user).first()
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            item = form.save(commit=False)
            item.user = request.user
            item.save()
            messages.success(request, "Your profile has been saved.")
            return redirect("dashboard")
    else:
        form = ProfileForm(instance=profile)
    return render(request, "profile_form.html", {"form": form})


@login_required
def search_profiles(request):
    own_profile = Profile.objects.filter(user=request.user).first()
    if not own_profile:
        messages.info(request, "Complete your profile before searching for matches.")
        return redirect("edit_profile")
    queryset = _fictional_profiles(
        Profile.objects.filter(is_visible=True).exclude(user=request.user).select_related("user")
    )
    params = request.GET
    q, city = params.get("q", "").strip(), params.get("city", "").strip()
    education, profession = params.get("education", "").strip(), params.get("profession", "").strip()
    gender, interests = params.get("gender", "").strip(), params.get("interests", "").strip()
    languages = params.get("languages", "").strip()
    if q:
        queryset = queryset.filter(
            Q(display_name__icontains=q) | Q(profession__icontains=q) |
            Q(education__icontains=q) | Q(city__icontains=q)
        )
    if city:
        queryset = queryset.filter(city__icontains=city)
    if education:
        queryset = queryset.filter(education__icontains=education)
    if profession:
        queryset = queryset.filter(profession__icontains=profession)
    if gender in dict(Profile.GENDER_CHOICES):
        queryset = queryset.filter(gender=gender)
    if interests:
        queryset = queryset.filter(interests__icontains=interests)
    if languages:
        queryset = queryset.filter(languages__icontains=languages)
    profiles = list(queryset)
    age_range = params.get("age_range", "18-30").strip()
    min_age, max_age = params.get("min_age", "").strip(), params.get("max_age", "").strip()
    if age_range and age_range != "any" and not (
        min_age.isdigit() or max_age.isdigit()
    ):
        age_parts = age_range.split("-", maxsplit=1)
        if len(age_parts) == 2 and all(part.isdigit() for part in age_parts):
            min_age, max_age = age_parts
    selected_age_range = age_range or (
        f"{min_age}-{max_age}" if min_age.isdigit() and max_age.isdigit() else "any"
    )
    if min_age.isdigit():
        profiles = [person for person in profiles if person.age >= int(min_age)]
    if max_age.isdigit():
        profiles = [person for person in profiles if person.age <= int(max_age)]

    favourites = set(Favourite.objects.filter(user=request.user).values_list("profile_id", flat=True))
    for candidate in profiles:
        candidate.match = compatibility(own_profile, candidate)
        candidate.is_favourite = candidate.pk in favourites
    _set_request_statuses(profiles, request.user)
    return render(request, "search.html", {
        "profiles": profiles, "filters": params,
        "gender_choices": Profile.GENDER_CHOICES,
        "selected_age_range": selected_age_range,
    })


@login_required
def profile_detail(request, user_id):
    profile = get_object_or_404(
        _fictional_profiles(Profile.objects.select_related("user")),
        user_id=user_id,
    )
    if not profile.is_visible and profile.user_id != request.user.id:
        messages.info(request, "This member has made their profile private.")
        return redirect("search_profiles")
    if profile.user_id != request.user.id:
        ProfileView.objects.create(profile=profile, viewer=request.user)
    own_profile = Profile.objects.filter(user=request.user).first()
    match = compatibility(own_profile, profile) if own_profile and profile.user_id != request.user.id else None
    request_item = Interest.objects.filter(sender=request.user, receiver=profile.user).first()
    is_favourite = Favourite.objects.filter(user=request.user, profile=profile).exists()
    return render(request, "profile_detail.html", {
        "profile": profile, "match": match, "request_item": request_item,
        "is_favourite": is_favourite,
        "view_count": ProfileView.objects.filter(profile=profile).count(),
    })


@login_required
@require_POST
def send_interest(request, user_id):
    wants_json = _wants_json(request)
    if not Profile.objects.filter(user=request.user).exists():
        message = "Complete your profile before sending an interest request."
        if wants_json:
            return JsonResponse({"ok": False, "message": message}, status=400)
        messages.info(request, message)
        return redirect("edit_profile")
    if settings.PUBLIC_DEMO_MODE and not request.user.username.startswith("sample_"):
        if wants_json:
            return JsonResponse(
                {"ok": False, "message": "Only fictional sample accounts can send requests."},
                status=403,
            )
        messages.error(request, "Only fictional sample accounts can send requests.")
        return redirect("search_profiles")
    receiver = User.objects.filter(id=user_id).first()
    if receiver is None:
        if wants_json:
            return JsonResponse({"ok": False, "message": "That profile is not available."}, status=404)
        raise Http404("That profile is not available.")
    if receiver == request.user or not Profile.objects.filter(user=receiver, is_visible=True).exists():
        message = "That profile is not available."
        if wants_json:
            return JsonResponse({"ok": False, "message": message}, status=404)
        messages.error(request, message)
        return redirect("search_profiles")
    lower_id, higher_id = sorted((request.user.id, receiver.id))
    pair_key = f"{lower_id}:{higher_id}"
    try:
        with transaction.atomic():
            interest, created = Interest.objects.get_or_create(
                pair_key=pair_key,
                defaults={"sender": request.user, "receiver": receiver},
            )
            if created:
                Notification.objects.create(
                    user=receiver, actor=request.user,
                    message=f"{request.user.username} sent you an interest request.",
                )
    except IntegrityError:
        try:
            interest = Interest.objects.filter(pair_key=pair_key).first()
        except DatabaseError:
            logger.exception(
                "Could not check the status of an interest request from user %s to user %s.",
                request.user.pk,
                receiver.pk,
            )
            message = "We couldn't send your interest request right now. Please try again."
            if wants_json:
                return JsonResponse({"ok": False, "message": message}, status=503)
            messages.error(request, message)
            return redirect("search_profiles")
        if interest is None:
            logger.exception(
                "Failed to save interest request from user %s to user %s.",
                request.user.pk,
                receiver.pk,
            )
            message = "We couldn't send your interest request right now. Please try again."
            if wants_json:
                return JsonResponse({"ok": False, "message": message}, status=500)
            messages.error(request, message)
            return redirect("search_profiles")
        created = False
    except DatabaseError:
        logger.exception(
            "Failed to save interest request from user %s to user %s.",
            request.user.pk,
            receiver.pk,
        )
        message = "We couldn't send your interest request right now. Please try again."
        if wants_json:
            return JsonResponse({"ok": False, "message": message}, status=503)
        messages.error(request, message)
        return redirect("search_profiles")
    is_outgoing = interest.sender_id == request.user.id
    if created:
        message = "Interest sent successfully!"
    elif is_outgoing:
        message = "You have already sent an interest request to this member."
    else:
        message = "This member has already sent you an interest request."
    if wants_json:
        return JsonResponse({
            "ok": is_outgoing,
            "created": created,
            "direction": "sent" if is_outgoing else "received",
            "request_status": interest.status,
            "message": message,
        }, status=200 if is_outgoing else 409)
    if created:
        messages.success(request, message)
    else:
        messages.info(request, message)
    referer = request.META.get("HTTP_REFERER", "")
    if referer and url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}):
        return redirect(referer)
    return redirect("search_profiles")


@login_required
@require_POST
def update_interest(request, interest_id, action):
    interests = Interest.objects.all()
    if settings.PUBLIC_DEMO_MODE:
        interests = interests.filter(sender__username__startswith="sample_")
    interest = get_object_or_404(interests, id=interest_id, receiver=request.user)
    if action not in ("accept", "decline") or interest.status != "Pending":
        messages.error(request, "This request can no longer be updated.")
        return redirect("received_requests")
    with transaction.atomic():
        interest.status = "Accepted" if action == "accept" else "Declined"
        interest.save(update_fields=["status"])
        if action == "accept":
            Conversation.objects.get_or_create(interest=interest)
            connected_message = "You are now connected! You can start messaging."
            for user, actor in (
                (request.user, interest.sender),
                (interest.sender, request.user),
            ):
                Notification.objects.create(
                    user=user,
                    actor=actor,
                    message=connected_message,
                )
            sender_profile = Profile.objects.filter(user=interest.sender).only("display_name").first()
            request.session["connection_celebration"] = {
                "user_id": interest.sender_id,
                "member_name": sender_profile.display_name if sender_profile else interest.sender.username,
            }
            return redirect("conversation_detail", user_id=interest.sender_id)
    messages.success(request, f"Interest request {interest.status.lower()}.")
    return redirect("received_requests")


@login_required
def request_list(request, kind):
    request_items = Interest.objects.all()
    if settings.PUBLIC_DEMO_MODE:
        request_items = request_items.filter(
            sender__username__startswith="sample_",
            receiver__username__startswith="sample_",
        )
    if kind == "received":
        items = request_items.filter(
            receiver=request.user, status="Pending"
        ).select_related("sender", "sender__profile")
        title = "Received requests"
    elif kind == "sent":
        items = request_items.filter(
            sender=request.user
        ).select_related("receiver", "receiver__profile")
        title = "Sent requests"
    else:
        accepted = request_items.filter(
            Q(sender=request.user) | Q(receiver=request.user), status="Accepted"
        ).select_related("sender", "receiver", "sender__profile", "receiver__profile").order_by(
            "created_at", "pk"
        )
        items = []
        seen_pairs = set()
        for item in accepted:
            if item.pair_key not in seen_pairs:
                items.append(item)
                seen_pairs.add(item.pair_key)
        title = "Accepted connections"
    return render(request, "requests.html", {"items": items, "kind": kind, "title": title})


@login_required
def conversations(request):
    return conversation_inbox(request)


@login_required
def conversation_detail(request, user_id):
    return conversation_inbox(request, user_id=user_id)


def conversation_inbox(request, user_id=None):
    accepted_requests = Interest.objects.all()
    if settings.PUBLIC_DEMO_MODE:
        accepted_requests = accepted_requests.filter(
            sender__username__startswith="sample_",
            receiver__username__startswith="sample_",
        )
    accepted = accepted_requests.filter(status="Accepted").filter(
        Q(sender=request.user) | Q(receiver=request.user)
    ).select_related(
        "sender", "receiver", "sender__profile", "receiver__profile",
    ).order_by("created_at", "pk")
    conversations_by_user = {}
    for connection in accepted:
        member = connection.receiver if connection.sender_id == request.user.id else connection.sender
        conversation, _ = Conversation.objects.get_or_create(interest=connection)
        conversation.other_member = member
        conversation.unread_count = conversation.messages.filter(
            read_at__isnull=True,
        ).exclude(sender=request.user).count()
        conversation.latest_message = conversation.messages.order_by(
            "-created_at", "-pk",
        ).first()
        conversations_by_user[member.id] = conversation

    search_query = request.GET.get("q", "").strip()
    visible_conversations = list(conversations_by_user.values())
    visible_conversations.sort(
        key=lambda conversation: (conversation.updated_at, conversation.pk),
        reverse=True,
    )
    if search_query:
        visible_conversations = [
            conversation for conversation in visible_conversations
            if search_query.casefold() in (
                conversation.other_member.profile.display_name
                if hasattr(conversation.other_member, "profile")
                else conversation.other_member.username
            ).casefold()
        ]

    active_conversation = None
    member = None
    items = []
    form = MessageForm()
    connection_celebration = None
    if user_id is not None:
        active_conversation = conversations_by_user.get(user_id)
        if active_conversation is None:
            connection = get_object_or_404(
                accepted_requests.filter(status="Accepted").filter(
                    Q(sender=request.user, receiver_id=user_id)
                    | Q(receiver=request.user, sender_id=user_id)
                )
            )
            active_conversation, _ = Conversation.objects.get_or_create(interest=connection)
            active_conversation.other_member = (
                connection.receiver if connection.sender_id == request.user.id else connection.sender
            )
        member = active_conversation.other_member
        pending_celebration = request.session.get("connection_celebration")
        if pending_celebration and pending_celebration.get("user_id") == user_id:
            connection_celebration = request.session.pop("connection_celebration")
        if request.method == "POST":
            form = MessageForm(request.POST)
            if form.is_valid():
                message = form.save(commit=False)
                message.conversation = active_conversation
                message.sender = request.user
                message.save()
                sender_profile = Profile.objects.filter(user=request.user).only("display_name").first()
                sender_name = sender_profile.display_name if sender_profile else request.user.username
                Notification.objects.create(
                    user=member,
                    actor=request.user,
                    message=f"{sender_name} sent you a message.",
                )
                return redirect("conversation_detail", user_id=member.id)
        Message.objects.filter(
            conversation=active_conversation,
            read_at__isnull=True,
        ).exclude(sender=request.user).update(read_at=timezone.now())
        items = active_conversation.messages.select_related("sender").all()

    return render(request, "chat.html", {
        "conversations": visible_conversations,
        "active_conversation": active_conversation,
        "member": member,
        "items": items,
        "form": form,
        "search_query": search_query,
        "connection_celebration": connection_celebration,
    })


@login_required
@require_POST
def toggle_favourite(request, profile_id):
    if settings.PUBLIC_DEMO_MODE and not request.user.username.startswith("sample_"):
        raise Http404("Only fictional sample accounts can manage favourites.")
    profile = get_object_or_404(
        _fictional_profiles(Profile.objects.all()),
        pk=profile_id,
        is_visible=True,
    )
    if profile.user_id == request.user.id:
        messages.error(request, "You cannot shortlist your own profile.")
    else:
        favourite, created = Favourite.objects.get_or_create(user=request.user, profile=profile)
        if not created:
            favourite.delete()
            messages.info(request, "Profile removed from your shortlist.")
        else:
            messages.success(request, "Profile added to your shortlist.")
    referer = request.META.get("HTTP_REFERER", "")
    if referer and url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}):
        return redirect(referer)
    return redirect("search_profiles")


@login_required
def favourites(request):
    profiles = _fictional_profiles(
        Profile.objects.filter(favourited_by__user=request.user, is_visible=True).select_related("user")
    )
    own_profile = Profile.objects.filter(user=request.user).first()
    profiles = list(profiles)
    for candidate in profiles:
        candidate.match = compatibility(own_profile, candidate) if own_profile else None
    return render(request, "favourites.html", {"profiles": profiles})


@login_required
def notifications(request):
    items = request.user.notifications.select_related("actor")
    items.filter(is_read=False).update(is_read=True)
    return render(request, "notifications.html", {"notifications": items})
