import os
import re
import time
from typing import List, Optional

from atproto import Client
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_caching import Cache
from pandas import DataFrame
from PIL import Image

from analytics.aggregations import (
    agg_engagement_by_hour,
    agg_engagement_rate,
    agg_post_engagement_by_post_day,
    agg_post_engagement_by_post_hour,
    agg_user_feed_dataframe,
    cohort_curves_likes,
    embed_type_agg_user_feed_dataframe,
    get_user_feed_df,
    stacked_agg_user_feed_dataframe,
)
from analytics.engagement import (
    get_engagement_df,
    get_engagement_score,
    get_likes_df,
    get_reposts_df,
    get_top_followers,
)
from analytics.top_posts import (
    get_most_bookmarked_post,
    get_most_liked_post,
    get_most_reposted_post,
)
from bluesky_client.get_author_feed import get_author_feed
from bluesky_client.get_post_likes import get_post_likes
from bluesky_client.get_post_reposts import get_post_reposts
from bluesky_client.get_profile import get_followers, get_follows, get_profile
from bluesky_client.schemas.profile import Profile
from config import (
    ALLOWED_EXTENSIONS,
    QUEUE_DB_PATH,
    TIMEZONE,
    UPLOAD_FOLDER,
    UPLOAD_PATH,
    USER_HANDLE,
    USER_PASSWORD,
)
from scheduler.planner import Settings, change_settings, queue_view
from scheduler.store import Store

# Bluesky's limit. It counts visible characters, so this is never too generous.
MAX_CAPTION = 300

app = Flask(__name__)
app.config["CACHE_TYPE"] = "SimpleCache"  # or 'redis', 'filesystem', etc.
cache = Cache(app)
store = Store(QUEUE_DB_PATH)

# Config
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


def upload_problem(file) -> Optional[str]:
    """Why this upload can't be posted, or None if it can."""
    if not file or not file.filename:
        return "Choose a photo first."
    if file.filename.rsplit(".", 1)[-1].lower() not in ALLOWED_EXTENSIONS:
        return "Only JPEG and PNG photos can be posted. Videos and GIFs can't yet."
    try:
        with Image.open(file.stream, formats=["JPEG", "PNG"]) as image:
            image.verify()
    except Exception:
        return "That file can't be read as a JPEG or PNG photo."
    file.stream.seek(0)
    return None


def caption_problem(caption: str) -> Optional[str]:
    if len(caption) > MAX_CAPTION:
        return f"Captions can be up to {MAX_CAPTION} characters."
    return None


def current_queue() -> dict:
    return queue_view(store, int(time.time()), TIMEZONE)


def render_queue():
    return render_template("_sortable_list.html", **current_queue())


def login_client() -> tuple[Client, str]:
    client = Client()
    client.login(USER_HANDLE, USER_PASSWORD)
    client_did = client.me.did
    return client, client_did


@cache.cached(timeout=600, key_prefix="user_feed")
def get_user_feed() -> List:
    client, client_did = login_client()
    return get_author_feed(client, client_did)


@cache.cached(timeout=600, key_prefix="feed_df")
def get_user_feed_dataframe(user_feed: list, handle: str) -> DataFrame:
    return get_user_feed_df(user_feed, handle)


@cache.cached(timeout=600, key_prefix="user_profile")
def get_user_profile() -> Profile:
    client, client_did = login_client()
    return get_profile(client, client_did)


@cache.cached(timeout=600, key_prefix="user_follows")
def get_user_follows() -> list:
    client, client_did = login_client()
    return get_follows(client, client_did)


@cache.cached(timeout=600, key_prefix="user_followers")
def get_user_followers() -> list:
    client, client_did = login_client()
    return get_followers(client, client_did)


@cache.cached(timeout=3600, key_prefix="post_likes")
def get_user_post_likes(user_feed: list) -> list:
    client, _ = login_client()
    return get_post_likes(client, user_feed, USER_HANDLE)


@cache.cached(timeout=3600, key_prefix="likes_df")
def get_likes_dataframe(likes: list, follows: list, followers: list) -> DataFrame:
    return get_likes_df(likes, follows, followers)


@cache.cached(timeout=3600, key_prefix="post_reposts")
def get_user_post_reposts(user_feed: list) -> list:
    client, _ = login_client()
    return get_post_reposts(client, user_feed, USER_HANDLE)


@cache.cached(timeout=3600, key_prefix="reposts_df")
def get_reposts_dataframe(likes: list, follows: list, followers: list) -> DataFrame:
    return get_reposts_df(likes, follows, followers)


@cache.cached(timeout=3600, key_prefix="engagement_df")
def get_engagement_dataframe(
    feed_posts: dict, likes_df: DataFrame, reposts_df: DataFrame
) -> DataFrame:
    return get_engagement_df(feed_posts, likes_df, reposts_df, USER_HANDLE)


# Served from the site root so the manifest's start_url/scope "./" cover the whole app.
APP_ICON_FILES = (
    "manifest.json",
    "icon.svg",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
    "apple-touch-icon.png",
)


@app.route("/<any({}):filename>".format(", ".join(repr(f) for f in APP_ICON_FILES)))
def app_icon(filename):
    return send_from_directory(os.path.join(app.static_folder, "icons"), filename)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/upload")
def upload():
    return render_template("upload.html", max_caption=MAX_CAPTION)


@app.route("/upload", methods=["POST"])
def upload_photo():
    """Add one photo. The page sends a batch one at a time, and shows any error text."""
    file = request.files.get("file")
    caption = request.form.get("caption", "").strip()
    # The page picks the ID, so sending a photo again after a lost reply adds nothing.
    upload_id = request.form.get("id", "")
    problem = upload_problem(file) or caption_problem(caption)
    if not problem and not re.fullmatch(r"[0-9a-f]{32}", upload_id):
        problem = "Something went wrong. Reload the page and try again."
    if problem:
        return problem, 400
    filename = f"{upload_id}.{file.filename.rsplit('.', 1)[-1].lower()}"
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
    store.add_upload(os.path.join(UPLOAD_PATH, filename), caption)
    return "", 201


@app.route("/gallery")
def gallery():
    queue = current_queue()
    feed_posts = get_user_feed()
    external_paths = [thumb.embed.thumbnail for thumb in feed_posts]
    likes = [post.like_count for post in feed_posts]
    return render_template(
        "gallery.html",
        upcoming=queue["publishing"] + queue["queued"] + queue["drafts"],
        external_paths=external_paths,
        likes=likes,
    )


@app.route("/analytics", methods=["GET"])
def analytics():
    period = request.args.get("period", "month")  # default to month
    feed_posts = get_user_feed()
    feed_df = get_user_feed_dataframe(feed_posts, USER_HANDLE)
    user_profile = get_user_profile()
    handle = user_profile.handle
    followers_count = user_profile.followers_count
    following_count = user_profile.follows_count
    engagement_rate = get_engagement_score(feed_df, followers_count, period)
    total_likes = agg_user_feed_dataframe(
        feed_df, "total_likes", "like_count", "sum", period
    )
    likes = sum(total_likes["values"])
    total_posts = agg_user_feed_dataframe(
        feed_df, "total_posts", "like_count", "count", period
    )
    posts = sum(total_posts["values"])
    avg_likes = agg_user_feed_dataframe(
        feed_df, "average_likes", "like_count", "mean", period
    )
    average_likes = round(likes / posts, 0)
    stacked_totals = stacked_agg_user_feed_dataframe(feed_df, "sum", period)
    stacked_averages = stacked_agg_user_feed_dataframe(feed_df, "mean", period)
    top_liked_post_img, top_liked_post_count = get_most_liked_post(
        feed_posts, USER_HANDLE
    )
    top_bookmarked_post_img, top_bookmarked_post_count = get_most_bookmarked_post(
        feed_posts, USER_HANDLE
    )
    top_reposted_post_img, top_reposted_post_count = get_most_reposted_post(
        feed_posts, USER_HANDLE
    )
    avg_likes_by_type = embed_type_agg_user_feed_dataframe(
        feed_df, "average_likes", "like_count", "mean", period
    )
    post_engagement_by_post_day = agg_post_engagement_by_post_day(feed_df)
    post_engagement_by_post_hour = agg_post_engagement_by_post_hour(feed_df)
    return render_template(
        "analytics.html",
        handle=handle,
        followers=followers_count,
        following=following_count,
        posts=posts,
        engagement_rate=engagement_rate,
        average_likes=average_likes,
        top_liked_post_img=top_liked_post_img,
        top_likes_count=top_liked_post_count,
        top_bookmarked_post_img=top_bookmarked_post_img,
        top_bookmarked_count=top_bookmarked_post_count,
        top_reposted_post_img=top_reposted_post_img,
        top_reposted_count=top_reposted_post_count,
        total_likes=total_likes,
        avg_likes=avg_likes,
        total_posts=total_posts,
        stacked_totals=stacked_totals,
        stacked_averages=stacked_averages,
        average_likes_by_type=avg_likes_by_type,
        post_engagement_by_post_day=post_engagement_by_post_day,
        post_engagement_by_post_hour=post_engagement_by_post_hour,
    )


@app.route("/engagement", methods=["GET"])
def engagement():
    return render_template("engagement.html")


@app.route("/engagement/likes-data", methods=["GET"])
def engagement_likes_data():
    period = request.args.get("period", "month")  # default to month
    feed_posts = get_user_feed()
    likes_data = get_user_post_likes(feed_posts)
    followers = get_user_followers()
    follows = get_user_follows()
    likes_df = get_likes_dataframe(likes_data, follows, followers)
    reposts_data = get_user_post_reposts(feed_posts)
    reposts_df = get_reposts_dataframe(reposts_data, follows, followers)
    engagement_df = get_engagement_dataframe(feed_posts, likes_df, reposts_df)
    engagement_over_time = agg_engagement_rate(engagement_df, period)
    engagement_by_hour = agg_engagement_by_hour(engagement_df)
    cohort_curves = cohort_curves_likes(engagement_df, period)
    top_followers = get_top_followers(engagement_df, 15)
    return jsonify(
        {
            "engagement_over_time": engagement_over_time,
            "engagement_by_hour": engagement_by_hour,
            "cohort_curves": cohort_curves,
            "top_followers": top_followers,
        }
    )


@app.route("/schedule")
def schedule():
    return render_template("schedule.html", **current_queue())


@app.route("/settings", methods=["POST"])
def save_settings():
    try:
        settings = Settings(
            *(int(request.form[k]) for k in ("per_week", "first_hour", "last_hour"))
        )
    except ValueError as e:
        page = render_template(
            "schedule.html", settings_error=str(e), **current_queue()
        )
        return page, 400
    change_settings(store, settings, int(time.time()), TIMEZONE)
    return redirect(url_for("schedule"))


@app.route("/update_order", methods=["POST"])
def update_order():
    store.reorder([int(post_id) for post_id in request.get_json()["order"]])
    return render_queue()


@app.route("/update_text", methods=["POST"])
def update_text():
    data = request.get_json()
    caption = data.get("text", "").strip()
    problem = caption_problem(caption)
    if problem:
        return problem, 400
    return changed(store.set_caption(int(data["id"]), caption))


@app.route("/remove", methods=["POST"])
def remove():
    return changed(store.remove(int(request.get_json()["id"])))


@app.route("/retry", methods=["POST"])
def retry():
    return changed(store.retry(int(request.get_json()["id"])))


def changed(done: bool):
    if not done:
        return "This post is being sent or has changed. Reload the page.", 409
    return render_queue()


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5555)
