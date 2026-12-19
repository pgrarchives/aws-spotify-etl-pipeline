"""Configurable Spotify extraction and transformation Lambda handlers.

Deploy extraction_handler and transformation_handler separately. The original
deployment ZIPs are retained for historical reference, not for new deployments.
"""
import csv
import io
import json
import os
from datetime import datetime, timezone

ALBUM_FIELDS = ("album_id", "album_name", "album_release_date", "album_total_tracks", "album_url")
ARTIST_FIELDS = ("artist_id", "artist_name", "external_url")
SONG_FIELDS = ("song_id", "song_name", "song_duration", "song_url", "song_popularity", "song_added", "album_id", "artist_id")


def transform(payload):
    """Normalize a Spotify playlist payload into three relational tables."""
    albums, artists, songs = {}, {}, []
    for row in payload.get("items", []):
        track = row.get("track") or {}
        album = track.get("album") or {}
        if not track.get("id") or not album.get("id"):
            continue
        album_id = album["id"]
        albums[album_id] = dict(zip(ALBUM_FIELDS, (
            album_id, album.get("name"), album.get("release_date"),
            album.get("total_tracks"), (album.get("external_urls") or {}).get("spotify")
        )))
        track_artists = track.get("artists") or []
        for artist in track_artists:
            if artist.get("id"):
                artists[artist["id"]] = dict(zip(ARTIST_FIELDS, (
                    artist["id"], artist.get("name"), artist.get("href")
                )))
        primary = next((a.get("id") for a in track_artists if a.get("id")), None)
        songs.append(dict(zip(SONG_FIELDS, (
            track["id"], track.get("name"), track.get("duration_ms"),
            (track.get("external_urls") or {}).get("spotify"), track.get("popularity"),
            row.get("added_at"), album_id, primary
        ))))
    return {"album": list(albums.values()), "artists": list(artists.values()), "songs": songs}


def csv_bytes(records, fields):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(records)
    return buffer.getvalue().encode("utf-8")


def extraction_handler(event, context):
    import boto3
    import spotipy
    from spotipy.oauth2 import SpotifyClientCredentials

    client = spotipy.Spotify(auth_manager=SpotifyClientCredentials(
        client_id=os.environ["SPOTIPY_CLIENT_ID"],
        client_secret=os.environ["SPOTIPY_CLIENT_SECRET"]
    ))
    page = client.playlist_tracks(os.environ["SPOTIFY_PLAYLIST_ID"])
    items = list(page.get("items", []))
    while page.get("next"):
        page = client.next(page)
        items.extend(page.get("items", []))
    bucket = os.environ["SPOTIFY_BUCKET"]
    key = "raw_data/to_processed/spotify_raw_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
    boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=json.dumps({"items": items}), ContentType="application/json")
    return {"raw_key": key, "items": len(items)}


def transformation_handler(event, context):
    import boto3

    bucket = os.environ["SPOTIFY_BUCKET"]
    s3 = boto3.client("s3")
    fields = {"album": ALBUM_FIELDS, "artists": ARTIST_FIELDS, "songs": SONG_FIELDS}
    processed = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="raw_data/to_processed/"):
        for item in page.get("Contents", []):
            key = item["Key"]
            if not key.endswith(".json"):
                continue
            payload = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
            tables = transform(payload)
            stem = key.rsplit("/", 1)[-1][:-5]
            for name, records in tables.items():
                target = f"transformed_data/{name}/{name}_{stem}.csv"
                s3.put_object(Bucket=bucket, Key=target, Body=csv_bytes(records, fields[name]), ContentType="text/csv")
            # Copy before deleting the staging object, matching the original workflow.
            s3.copy_object(Bucket=bucket, CopySource={"Bucket": bucket, "Key": key},
                           Key="raw_data/processed/" + key.rsplit("/", 1)[-1])
            s3.delete_object(Bucket=bucket, Key=key)
            processed += 1
    return {"processed": processed}
