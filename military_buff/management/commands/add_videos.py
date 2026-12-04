
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.timezone import now   


from military_buff.models import (
    Region,
    TimePeriod,
    VideoPlaylist,
    Video
)


class Command(BaseCommand):

    help = "Add Yarnhub WW2 European videos"

    @transaction.atomic
    def handle(self, *args, **kwargs):

        region, _ = Region.objects.get_or_create(
            name="Europe"
        )

        timeperiod, _ = TimePeriod.objects.get_or_create(
            name="Modern"
        )

        playlist, _ = VideoPlaylist.objects.get_or_create(
            name="Yarnhub WW2",
            region=region,
            timeperiod=timeperiod
        )

        videos = [
            (
                "The Battle of Stavelot",
                "0SOr3t2ayoU",
                "The fighting around Stavelot during "
                "the Battle of the Bulge in 1944."
            ),
            (
                "Shermans vs Panthers: Four Days of Hell",
                "Ms3jexVJfIg",
                "American and German armored forces "
                "during the Battle of Hurtgen Forest."
            ),
            (
                "The Ace Pilot Who Defied All the Odds",
                "Oj_JgkrEBHo",
                "The story of James Howard and American "
                "fighter operations over Germany."
            ),
            (
                "When Two B-17s Piggybacked",
                "3jAiW9ojYj8",
                "The extraordinary survival story of "
                "two American bombers over Germany."
            ),
            (
                "When a BF-109 spared a B-17",
                "SQe4roNR8Nc",
                "The remarkable encounter between "
                "Franz Stigler and Charlie Brown."
            ),
            (
                "How the Mighty Scharnhorst Was Sunk",
                "d7KRJ1YUKFs",
                "The Battle of North Cape between "
                "British and German naval forces."
            ),
            (
                "When Me 163s Battled P-51s",
                "pL6DQ2qGr3g",
                "An aerial engagement between German "
                "rocket interceptors and American fighters."
            ),
            (
                "When a Canary Flew At Tigers in the Mountains",
                "lbOyTN7MKCc",
                "Brazilian fighter pilots participating "
                "in the Italian campaign."
            ),
            (
                "When Rosie the Rocketer Obliterated Panzers",
                "hzUwLqmHuFo",
                "The story of American pilot Charles "
                "Carpenter during the European campaign."
            ),
            (
                "When US Medics Saved Germans",
                "X9kICMQ6DEM",
                "American medics treating wounded soldiers "
                "from both sides during the Normandy campaign."
            )
        ]

        for title, video_id, about in videos:

            video, created = Video.objects.update_or_create(
                title=title,
                playlist=playlist,
                defaults={
                    "url": f"https://www.youtube.com/embed/{video_id}",
                    "about": about,
                    "transcript": ""
                }
            )

            status = "Created" if created else "Updated"

            self.stdout.write(
                self.style.SUCCESS(f"{status}: {title}")
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Yarnhub WW2 playlist imported successfully"
            )
        )
