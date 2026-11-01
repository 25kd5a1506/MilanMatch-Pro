# MilanMatch Pro

MilanMatch Pro is a responsive Django and SQLite matrimonial-portal demonstration for the OOASE mini-project. The app includes account registration, adult-only profiles, member discovery, transparent matching, favourites, notifications, profile-view counts, and a database-backed interest-request workflow.

> **Academic demonstration only:** Seeded members are fictional adults. The homepage couple and three featured lifestyle portraits are crops from the design reference supplied for this project; other profile portraits are locally stored synthetic faces sourced from [Generated Photos](https://generated.photos). All selectable local profile portraits are stored with a 3840-pixel-long edge for high-resolution display. Upscaling increases pixel dimensions but does not restore original camera detail absent from the source images. No profile image is loaded remotely at runtime. Generated Photos' free personal-use license requires attribution; the site footer links to the source.

## Features

- Django account registration, login/logout, password validators, unique usernames and case-insensitive duplicate-email validation.
- Personal profiles with calculated adult age, profile completion, editable visibility, interests, lifestyle preferences, spoken languages, a selectable local portrait and optional personal photo upload (JPG, PNG or WebP; up to 5 MB).
- Search filters for name, age range, city, education, profession, gender, spoken language and shared interests.
- Profile detail pages, profile-view statistics, and shortlist/favourites.
- Send, receive, accept and decline interest requests; duplicate requests in either direction and self-requests are prevented by application checks and a database-unique user-pair key. Dashboard totals and Sent/Received request lists count pending requests only; accepted connections appear separately once per pair, and declined requests are excluded from pending totals.
- Private, persistent one-to-one messaging for accepted connections only. Each accepted interest has at most one conversation; messages are chronological, unread messages are counted and marked read when the chat opens, and message notifications do not include private message content.
- Notifications when an interest is received or accepted.
- A dashboard with suggested profiles, request totals, profile completion and match recommendations.
- A rose-themed, photo-led responsive interface with a private member sidebar, compatibility ring, and daily recommendation cards.
- Twenty-four idempotently seeded fictional adult women with distinct locally stored portraits from the supplied collage. Every seeded profile lists Telugu and a city in Andhra Pradesh or Telangana. A member's uploaded photo takes precedence over their selected sample portrait throughout the portal.
- Responsive burgundy, rose, cream and white interface, Bootstrap 5 and Bootstrap Icons.

## Compatibility score

The score is a documented rule-based demonstration, not scientifically validated matchmaking or an AI prediction. Shared interests contribute up to 40 points, proportionally to the Jaccard overlap between normalized interest lists. Education, profession, city and lifestyle each contribute up to 15 points using normalized word overlap; city comparison uses the city name before an optional comma-separated region. Only factors present in both profiles count toward the score denominator, so blank fields do not automatically lower a match. Scores are normalized to the available factors and capped at 100. Any comparable field is enough to produce a percentage; a match on city alone, for example, is scored against that available field. With no comparable data, the interface prompts the member to complete a profile instead of displaying a percentage. Dashboard, discovery and profile details use the same scoring function and show matching factors and shared interests.

## Windows setup and run

Open PowerShell in this project folder (the folder containing `manage.py`):

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py manage.py makemigrations
py manage.py migrate
py manage.py seed_profiles
py manage.py runserver
```

Open <http://127.0.0.1:8000/>. Every seeded sample profile has its own fictional adult Django user account and can receive, accept or decline interest requests.

### Demo account credentials

Run `py manage.py seed_profiles` before logging in. Every username below logs in to its own profile account; all accounts use the same local-demo password:

```text
Password: ***REMOVED***

Anjali Sharma       sample_01
Priya Reddy         sample_02
Meghana             sample_03
Sravani Rao         sample_04
Lahari Reddy        sample_05
Mounika Devi        sample_06
Keerthana           sample_07
Bhavana             sample_08
Harika              sample_09
Tara Fernandes      sample_10
Devika Bose         sample_11
Siri Lakshmi        sample_12
Nitya Varma         sample_13
Pavani Kumari       sample_14
Chandana Reddy      sample_15
Sowmya              sample_16
Vaishnavi           sample_17
Deepika Naidu       sample_18
Amrutha             sample_19
Sravya Krishna      sample_20
Akhila              sample_21
Sahithi              sample_22
Pooja Rani          sample_23
Aishwarya           sample_24
```

These are public demonstration credentials for local classroom testing only. Do not use this password for real accounts or deploy the sample accounts to a public production service. To open Django admin, first run `py manage.py createsuperuser`, then visit <http://127.0.0.1:8000/admin/>.

Run `py manage.py seed_profiles` again at any time; it updates the same twenty-four sample users and profiles instead of duplicating them, and restores the documented demo password for those accounts.

## Important workflows

1. Register a member and save an adult (18+) profile.
2. Discover profiles, try the filters and open a profile to inspect match factors.
3. Add a profile to the shortlist or send an interest request.
4. Log in as the recipient, open **Requests**, then accept or decline the pending request.
5. Accepting a request automatically creates the private conversation, notifies both members that they are connected, and opens the chat for the accepting member with a one-time romantic connection celebration and **Message Now** action. The sender sees the same connection notification and the new thread in **Messages**. The Messages navigation icon opens one integrated inbox with searchable conversations and the selected chat; incoming messages are marked read when that chat opens.
6. View pending sent/received requests, accepted connections and notifications. When a request is accepted or declined, it is removed from pending lists and dashboard totals on the next page load; accepted members appear only in Accepted Connections.
7. Edit profile visibility and completion fields from **My profile**.

Chats require an accepted interest connection. The server checks the accepted connection and current user on every chat request; conversations are unique per accepted interest, messages are limited to the two connection participants, and Django template escaping protects displayed message text. The inbox includes a conversation search, last-message preview/time, unread counts, and responsive split-pane chat. No phone number or email address is added to messages automatically.

## Project structure

```text
Matrimonial_Portal/
├── manage.py
├── requirements.txt
├── README.md
├── matrimonial_portal/       # Django settings and project URLs
├── profiles/                 # Models, forms, views, matching and seed command
│   ├── management/commands/seed_profiles.py
│   ├── context_processors.py # Unread message count
│   └── migrations/
├── templates/                # Shared layout, chat, inbox and page templates
├── media/                    # Member-uploaded profile photos (created as needed)
├── static/
│   ├── avatars/               # Locally stored profile portraits with 3840-pixel-long edges
│   ├── css/                   # Base, screenshot-inspired reference and chat styles
│   └── images/hero-couple.svg
└── db.sqlite3                 # Local development database (created by migrate)
```

## Notes

- SQLite is the development database. The local `db.sqlite3` is not required in a source distribution; migrations create its schema.
- Bootstrap, Bootstrap Icons and the display fonts are loaded from CDNs; a network connection is needed to fetch those presentation assets. The app logic, CSS, portraits and database remain local.
- Profile visibility controls discovery and direct access by other members. This is a classroom prototype, not a production privacy or identity-verification system.
- Before deployment, configure a private `SECRET_KEY`, `DEBUG=False`, production `ALLOWED_HOSTS`, HTTPS/security settings, and a production-grade database and hosting environment.
