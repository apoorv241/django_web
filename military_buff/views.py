from django.shortcuts import render,redirect
from django.http import HttpResponse
from django.http import JsonResponse
from .models import Region, TimePeriod, Book , Game  ,VideoPlaylist, Video
from django.db.models import Count
from django.shortcuts import get_object_or_404 
from django.views.decorators.http import require_GET

from django.contrib import messages
from .forms import SuggestionForm

import uuid
import json
# Create your views here.

@require_GET
def home(request):
    return render(request, 'military_buff/home.html')

@require_GET
def books(request):
    regions = Region.objects.all()
    time_periods = TimePeriod.objects.all()
    context = {
        'regions': regions,
        'time_periods': time_periods
    }
    return render(request, 'military_buff/books.html',context)

@require_GET
def games(request):
    regions = Region.objects.all()
    time_periods = TimePeriod.objects.all()
    context = {
        'regions': regions,
        'time_periods': time_periods
    }
    return render(request, 'military_buff/games.html',context)

@require_GET
def fetch_books(request, timeperiod_id, region_id):

    books = Book.objects.filter(
        timeperiod_id=timeperiod_id,
        region_id=region_id
    ).values(
        'id',
        'name',
        'author',
        'photo_url',
        'review',
        'about_the_author',
        'buy_url',
    )

    return JsonResponse({
        'books': list(books)
    })



@require_GET
def fetch_games(request, timeperiod_id, region_id):

    games = Game.objects.filter(
        timeperiod_id=timeperiod_id,
        region_id=region_id
    ).values(
        'id',
        'name',
        'photo_url',
        'review',
        'about_the_game',
        'website_url',
    )

    return JsonResponse({
        'games': list(games)
    })
    
@require_GET
def videos_page(request):

    context = {
        "time_periods": TimePeriod.objects.all(),
        "regions": Region.objects.all()
    }

    return render(
        request,
        "military_buff/videos.html",
        context
    )


# AJAX 1: Get playlists by region and time period
@require_GET
def fetch_video_playlists(request, timeperiod_id, region_id):

    playlists = VideoPlaylist.objects.filter(
        timeperiod_id=timeperiod_id,
        region_id=region_id
    ).annotate(
        video_count=Count("videos")
    ).values(
        "id",
        "name",
        "about",
        "video_count"
    ).order_by("name")

    return JsonResponse({
        "playlists": list(playlists)
    })


# AJAX 2: Get videos belonging to the selected playlist
@require_GET
def fetch_playlist_videos(request, playlist_id):

    playlist = get_object_or_404(
        VideoPlaylist,
        id=playlist_id
    )

    videos = Video.objects.filter(
        playlist=playlist
    ).order_by(
        "episode_number",
        "id"
    ).values(
        "id",
        "title",
        "url",
        "transcript",
        "about_the_video",
        "thumbnail_url",
        "episode_number"
    )

    return JsonResponse({
        "playlist": playlist.name,
        "videos": list(videos)
    })
    
import json
import logging

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from langchain_core.messages import HumanMessage

logger = logging.getLogger(__name__)



@require_POST
def chatbot(request):

    try:
        data = json.loads(request.body)

        if not isinstance(data, dict):
            return JsonResponse(
                {"error": "Invalid request"},
                status=400
            )

        question = data.get("message", "")

        if not isinstance(question, str) or not question.strip():
            return JsonResponse(
                {"error": "Message is required"},
                status=400
            )

        if len(question) > 1000:
            return JsonResponse(
                {"error": "Message is too long"},
                status=400
            )

        # Create a unique thread ID for each session
        if "chatbot_thread_id" not in request.session:
            request.session["chatbot_thread_id"] = str(uuid.uuid4())

        thread_id = request.session["chatbot_thread_id"]

        from .agents.history_agent import history_agent

        result = history_agent.invoke(
            {
                "messages": [
                    HumanMessage(content=question.strip())
                ]
            },
            config={
                "recursion_limit": 20,
                "configurable": {
                    "thread_id": thread_id
                }
            }
        )

        return JsonResponse({
            "answer": result["messages"][-1].content
        })

    except (ValueError, UnicodeError):
        return JsonResponse(
            {"error": "Invalid JSON"},
            status=400
        )

    except Exception:
        logger.exception("Chatbot execution failed")

        return JsonResponse(
            {"error": "AI service unavailable"},
            status=500
        )

def suggestions(request):

    if request.method == "POST":

        form = SuggestionForm(request.POST)

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Thank you! Your suggestion has been submitted successfully."
            )

            return redirect(request.path)

    else:

        form = SuggestionForm()

    return render(
        request,
        "military_buff/suggestions.html",
        {
            "form": form
        }
    )