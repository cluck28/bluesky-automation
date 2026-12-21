"""Reads a feed built from atproto's own types, so an upgrade that renames a field fails here."""

from types import SimpleNamespace as NS

from atproto import models

from bluesky_client.get_author_feed import get_author_feed

DID = "did:plc:aaaaaaaaaaaaaaaaaaaaaaaa"
CID = "bafyreihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku"
TIME = "2026-12-01T12:00:00.000Z"


def feed_response(**counts):
    post = {
        "$type": "app.bsky.feed.defs#postView",
        "uri": f"at://{DID}/app.bsky.feed.post/3labc",
        "cid": CID,
        "author": {"did": DID, "handle": "me.example.com"},
        "indexedAt": TIME,
        "record": {
            "$type": "app.bsky.feed.post",
            "text": "Hello #birds",
            "createdAt": TIME,
        },
        # Posts without a photo or video are skipped.
        "embed": {
            "$type": "app.bsky.embed.images#view",
            "images": [
                {
                    "thumb": "https://example.com/t",
                    "fullsize": "https://example.com/f",
                    "alt": "",
                }
            ],
        },
        **counts,
    }
    return models.AppBskyFeedGetAuthorFeed.Response.model_validate(
        {"feed": [{"post": post}]}
    )


def read(response):
    return get_author_feed(NS(get_author_feed=lambda **_: response), DID)


def test_reads_every_count():
    (post,) = read(
        feed_response(
            likeCount=5, quoteCount=4, replyCount=3, repostCount=2, bookmarkCount=1
        )
    )
    assert post.record.tags == ["birds"]
    assert (post.like_count, post.quote_count, post.reply_count) == (5, 4, 3)
    assert (post.repost_count, post.bookmark_count) == (2, 1)
