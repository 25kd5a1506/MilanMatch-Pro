import os
from datetime import date

from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from profiles.models import Profile


SAMPLE_PROFILES = [
    ("Anjali Sharma", "Hyderabad, Telangana", "B.Tech", "Software Engineer", "2002-03-16", "music, travel, books", "I enjoy music, exploring new places and finding a good book for a quiet evening.", "Non-smoker, loves travel, family-oriented"),
    ("Priya Reddy", "Warangal, Telangana", "M.Tech", "Data Scientist", "2000-09-02", "dance, movies, fitness", "I enjoy dance, thoughtful films and making time to stay active.", "Non-smoker, active, values family"),
    ("Meghana", "Vijayawada, Andhra Pradesh", "B.Tech", "Developer", "2001-08-11", "cooking, travel, art", "Creative at heart, happiest cooking something new or planning a trip.", "Vegetarian, non-smoker, enjoys travel"),
    ("Sravani Rao", "Visakhapatnam, Andhra Pradesh", "M.Sc., Computer Science", "UX Designer", "1998-06-25", "books, yoga, travel", "Most at home with a good novel, a yoga mat or a plan for somewhere new.", "Vegetarian, non-smoker, mindful living"),
    ("Lahari Reddy", "Guntur, Andhra Pradesh", "M.Des, Interaction Design", "UX Researcher", "1999-02-14", "photography, cycling, food", "I like noticing the little details on a city ride, behind a camera or around a dinner table.", "Non-smoker, active, enjoys cooking"),
    ("Mounika Devi", "Karimnagar, Telangana", "Chartered Accountant", "Finance Consultant", "1996-11-08", "painting, gardening, music", "Creative outside work, happiest with plants to care for and music in the background.", "Vegetarian, non-smoker, family values"),
    ("Keerthana", "Nellore, Andhra Pradesh", "M.B.B.S.", "Physician", "1997-08-29", "running, films, cooking", "I recharge with an early run, a good film and experimenting with comfort food.", "Non-smoker, active, community-minded"),
    ("Bhavana", "Khammam, Telangana", "M.Arch, Architecture", "Architect", "1999-03-16", "architecture, art, trekking", "Drawn to beautiful old buildings, bold art and trails that end with a view.", "Non-smoker, creative, enjoys outdoors"),
    ("Harika", "Tirupati, Andhra Pradesh", "M.Sc., Environmental Science", "Sustainability Lead", "1998-01-21", "nature, swimming, podcasts", "Working toward a greener future and finding balance outdoors and on long walks.", "Vegetarian, non-smoker, eco-conscious"),
    ("Tara Fernandes", "Visakhapatnam, Andhra Pradesh", "B.A., Communications", "Documentary Producer", "1997-07-04", "films, travel, photography", "I love a story with heart, a winding coastal drive and meeting people with different perspectives.", "Non-smoker, loves travel, social"),
    ("Devika Bose", "Hyderabad, Telangana", "M.A., Economics", "Policy Analyst", "1999-05-30", "classical music, books, cooking", "An analytical mind with a soft spot for classical concerts, home cooking and big questions.", "Non-smoker, home-loving, values learning"),
    ("Siri Lakshmi", "Nalgonda, Telangana", "B.Arch, Architecture", "Urban Planner", "1996-10-12", "cycling, history, hiking", "Interested in how cities grow; happiest on a bike or exploring a new trail.", "Non-smoker, active, enjoys travel"),
    ("Nitya Varma", "Secunderabad, Telangana", "B.Tech, Information Technology", "Product Manager", "2001-04-22", "badminton, music, cooking", "I enjoy bringing people together, playing badminton and trying family recipes.", "Non-smoker, active, family-oriented"),
    ("Pavani Kumari", "Rajahmundry, Andhra Pradesh", "M.Sc., Mathematics", "Data Analyst", "2000-12-03", "classical dance, books, gardening", "Classical dance keeps me grounded, and my balcony garden keeps me curious.", "Vegetarian, non-smoker, calm lifestyle"),
    ("Chandana Reddy", "Nizamabad, Telangana", "M.Pharm", "Research Associate", "1997-02-17", "painting, travel, films", "A curious researcher who loves weekend road trips and painting landscapes.", "Non-smoker, enjoys travel, family values"),
    ("Sowmya", "Ongole, Andhra Pradesh", "B.Com, Finance", "Business Analyst", "2002-07-09", "food, music, volunteering", "I like discovering local food, sharing playlists and giving time to community work.", "Non-smoker, social, community-minded"),
    ("Vaishnavi", "Suryapet, Telangana", "M.A., Psychology", "Counsellor", "1998-08-12", "yoga, reading, nature", "I value kind conversations, peaceful mornings and time in nature.", "Vegetarian, non-smoker, mindful living"),
    ("Deepika Naidu", "Anantapur, Andhra Pradesh", "B.Tech, Civil Engineering", "Project Engineer", "1996-01-28", "volleyball, travel, photography", "I enjoy team sports, open roads and capturing the small moments along the way.", "Non-smoker, active, likes travel"),
    ("Amrutha", "Mahbubnagar, Telangana", "M.Sc., Nutrition", "Nutritionist", "2000-03-06", "cooking, fitness, gardening", "I enjoy creating nourishing recipes and helping friends build healthy routines.", "Vegetarian, non-smoker, active"),
    ("Sravya Krishna", "Eluru, Andhra Pradesh", "M.Tech, Electronics", "Embedded Systems Engineer", "1997-09-15", "music, trekking, puzzles", "An engineer who loves a challenging puzzle, a good playlist and a mountain view.", "Non-smoker, outdoorsy, curious"),
    ("Akhila", "Medak, Telangana", "B.A., Fine Arts", "Illustrator", "2001-06-19", "illustration, films, baking", "I turn little everyday observations into sketches and love sharing something freshly baked.", "Non-smoker, creative, home-loving"),
    ("Sahithi", "Prakasam, Andhra Pradesh", "M.B.A., Human Resources", "HR Consultant", "1999-11-23", "dance, travel, books", "I enjoy meeting people, discovering new places and learning from every conversation.", "Non-smoker, social, enjoys travel"),
    ("Pooja Rani", "Hyderabad, Telangana", "B.Tech, Computer Science", "Cloud Engineer", "1995-05-18", "coding, cricket, music", "I enjoy solving problems at work and cheering for a close cricket match.", "Non-smoker, active, family-oriented"),
    ("Aishwarya", "Visakhapatnam, Andhra Pradesh", "M.Sc., Marine Biology", "Marine Researcher", "1998-12-26", "ocean, swimming, photography", "The coast feels like home, whether I am swimming, taking photos or reading by the sea.", "Vegetarian, non-smoker, nature-loving"),
]


class Command(BaseCommand):
    help = "Create or update 24 fictional adult Telugu-speaking women from Andhra Pradesh and Telangana."

    def handle(self, *args, **options):
        if not settings.DEBUG and not (
            settings.PUBLIC_DEMO_MODE and settings.ALLOW_PUBLIC_DEMO_ACCOUNTS
        ):
            raise CommandError(
                "Seeding demo accounts is disabled outside DEBUG mode unless fictional public demo mode is enabled."
            )
        demo_password = os.environ.get("DEMO_ACCOUNT_PASSWORD")
        if not demo_password:
            raise CommandError(
                "Set DEMO_ACCOUNT_PASSWORD in the environment before seeding demo accounts."
            )
        demo_password_hash = make_password(demo_password)
        for index, row in enumerate(SAMPLE_PROFILES, start=1):
            name, city, education, profession, dob, interests, about, lifestyle = row
            username = f"sample_{index:02}"
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": f"sample{index:02}@example.test"},
            )
            user_changed = False
            if user.email != f"sample{index:02}@example.test":
                user.email = f"sample{index:02}@example.test"
                user_changed = True
            if not user.is_active:
                user.is_active = True
                user_changed = True
            if not user.check_password(demo_password):
                user.password = demo_password_hash
                user_changed = True
            if user_changed:
                user.save(update_fields=["email", "is_active", "password"])
            Profile.objects.update_or_create(
                user=user,
                defaults={
                    "display_name": name,
                    "date_of_birth": date.fromisoformat(dob),
                    "gender": "Woman",
                    "city": city,
                    "education": education,
                    "profession": profession,
                    "interests": interests,
                    "about": about,
                    "lifestyle_preferences": lifestyle,
                    "languages": "Telugu",
                    "avatar": f"avatars/telugu-profile-{index:02}.webp",
                    "is_visible": True,
                },
            )
        self.stdout.write(
            self.style.SUCCESS(
                "Seeded 24 fictional adult Telugu-speaking women with demo accounts "
                "(safe to run again)."
            )
        )
