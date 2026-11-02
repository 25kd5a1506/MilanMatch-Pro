# MilanMatch Pro

MilanMatch Pro is a responsive Django and SQLite matrimonial-portal demonstration for the OOASE mini-project. The app includes account registration, adult-only profiles, member discovery, transparent matching, favourites, notifications, profile-view counts, and a database-backed interest-request workflow.

> **Academic demonstration only:** Seeded members are fictional adults. The homepage couple and three featured lifestyle portraits are crops from the design reference supplied for this project; other profile portraits are locally stored synthetic faces sourced from [Generated Photos](https://generated.photos). All selectable local profile portraits are stored with a 3840-pixel-long edge for high-resolution display. Upscaling increases pixel dimensions but does not restore original camera detail absent from the source images. No profile image is loaded remotely at runtime. Generated Photos' free personal-use license requires attribution; the site footer links to the source.

## Features

- Django account registration, login/logout, password validators, unique usernames and case-insensitive duplicate-email validation.
- Personal profiles with calculated adult age, profile completion, editable visibility, interests, lifestyle preferences, spoken languages, a selectable local portrait and optional personal photo upload (JPG, PNG or WebP; up to 5 MB).
- Search filters for name, age range, city, education, profession, gender, spoken language and shared interests.
- Profile detail pages, profile-view statistics, and shortlist/favourites.
- Send, receive, accept and decline interest requests; duplicate requests in either direction and self-requests are prevented by application checks and a database-unique user-pair key. The Sent Requests page shows outgoing requests with their current status, the Received page shows pending incoming requests, and the dashboard Sent Requests counter counts only pending outbound requests. Accepted connections appear separately once per pair.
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
py manage.py runserver
```

Open <http://127.0.0.1:8000/>. To create the fictional sample accounts for local request-workflow demonstrations, seed them using a password entered through a hidden PowerShell prompt:

```powershell
$securePassword = Read-Host "Choose a local-only demo-account password" -AsSecureString
$passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
try {
    $env:DEMO_ACCOUNT_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    py manage.py seed_profiles
}
finally {
    Remove-Item Env:DEMO_ACCOUNT_PASSWORD -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
}
```

All seeded users use the password entered for that local command. Do not reuse a real account password. Public demo seeding is permitted only with the explicit fictional-demo configuration in `render.yaml`.

## Render deployment

The repository includes a Render Blueprint in `render.yaml`. It configures PostgreSQL, a generated `SECRET_KEY`, `DEBUG=False`, exact host/CSRF settings, WhiteNoise static serving, migrations, and Gunicorn bound to Render's assigned port. The web service does not seed or reset demo accounts at startup. Initialize or rotate the fictional demo accounts once using the private Render Shell procedure below. Public registration is disabled; authentication and discovery are limited to fictional `sample_` accounts, and sample profiles are read-only.

Uploaded profile photos are stored in the local `media/` directory, which is intentionally excluded from Git. Render web filesystems are ephemeral by default, so uploads may be lost on redeploy. Configure a persistent disk or an appropriate private object-storage service before relying on uploaded photos. Do not copy the development SQLite database or real user photos into the deployment.

Keep `SECRET_KEY` and `DATABASE_URL` in environment variables only. Never copy demo credentials into public documentation, source control, deployment commands, or application logs. Local development can still use `DEMO_ACCOUNT_PASSWORD` when running the seed command.

### One-time Render demo account setup

After the web service is deployed, open its private interactive Shell in the Render dashboard and run:

```sh
python manage.py seed_profiles --generate-passwords --credentials-file /tmp/milanmatch-demo-credentials.csv
```

This command creates or updates the 24 fixed fictional profiles and assigns each `sample_01` through `sample_24` a unique, cryptographically generated password. It preserves interest requests, conversations, messages, and other database records. It does not print passwords to the application or deployment logs. It refuses to overwrite an existing credentials file. Run it once; running it again with a different file intentionally rotates the demo passwords.

Only in that private interactive Shell, retrieve the file so you can save it in a private password manager or local secure storage, then remove the temporary copy:

```sh
cat /tmp/milanmatch-demo-credentials.csv
rm -f /tmp/milanmatch-demo-credentials.csv
```

Do not run `cat` in deployment commands or paste the output into tickets, source control, public pages, or shared logs. The credentials file is created outside the project with owner-only permissions. Verify account initialization without revealing passwords:

```sh
python manage.py shell -c "from django.contrib.auth.models import User; print(User.objects.filter(username__startswith='sample_').count())"
```

The expected count is `24`. To test the workflow, use two different usernames from the private credentials file, send an interest from one, then log in as the other to accept or decline it.

The included Blueprint uses Render's free plans for a classroom demonstration. Free web services can spin down when idle, and free Render Postgres databases expire 30 days after creation. Review Render's current plan limits before applying the Blueprint; upgrade the database if the site must retain its data beyond that period.

## Public repository hygiene

- `.gitignore` excludes local databases, uploaded media, environment files, caches, virtual environments, and generated static output. Fictional portraits and required static assets under `static/` remain tracked.
- Keep `SECRET_KEY`, database URLs, and any storage credentials in Render environment variables; never commit `.env` files.
- The original history contained a literal Django `SECRET_KEY`, the local database, Python cache files, personal uploads, and a shared demo password. Reachable history was rewritten and pushed to the private GitHub repository. Treat the old key as compromised: rotate it and invalidate sessions if it was ever used in a deployed service. GitHub may retain cached objects, forks, and clones even after a force-push.
- The shared demo password has been removed from the current source, tests, and documentation. Locally, the seed command requires a password entered through a hidden PowerShell prompt. On Render, generate unique passwords with the private one-time Shell command above. Do not publish them.

### Fictional sample accounts

```text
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

These fictional usernames are for local classroom demonstrations; the repository does not publish their password. To open Django admin, first run `py manage.py createsuperuser`, then visit <http://127.0.0.1:8000/admin/>.

After securely setting `DEMO_ACCOUNT_PASSWORD`, `py manage.py seed_profiles` updates these same twenty-four sample users and profiles instead of duplicating them. Local seed runs apply the locally entered password to the sample accounts; the Render service does not run this command automatically.

## Important workflows

1. Register a member and save an adult (18+) profile.
2. Discover profiles, try the filters and open a profile to inspect match factors.
3. Add a profile to the shortlist or send an interest request.
4. Log in as the recipient, open **Requests**, then accept or decline the pending request.
5. Accepting a request automatically creates the private conversation, notifies both members that they are connected, and opens the chat for the accepting member with a one-time romantic connection celebration and **Message Now** action. The sender sees the same connection notification and the new thread in **Messages**. The Messages navigation icon opens one integrated inbox with searchable conversations and the selected chat; incoming messages are marked read when that chat opens.
6. View sent requests and their statuses, pending received requests, accepted connections and notifications. When a request is accepted or declined, it no longer contributes to the pending Sent Requests dashboard counter; its current status remains visible in Sent Requests.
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
