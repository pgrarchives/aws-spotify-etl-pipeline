import csv
import io
import unittest
from src.spotify_pipeline import transform, csv_bytes, ARTIST_FIELDS


class TransformTests(unittest.TestCase):
    def test_artist_identity_and_duplicate_album(self):
        artist = {"id": "artist-1", "name": "Example Artist", "href": "https://example.com/artist"}
        album = {"id": "album-1", "name": "Example Album"}
        track = {"id": "song-1", "name": "Example Song", "album": album, "artists": [artist]}
        rows = [{"track": track}, {"track": track}, {"track": None}]
        result = transform({"items": rows})
        self.assertEqual(len(result["album"]), 1)
        self.assertEqual(result["artists"][0]["artist_id"], "artist-1")
        self.assertEqual(result["songs"][0]["artist_id"], "artist-1")
        csv_rows = list(csv.DictReader(io.StringIO(csv_bytes(result["artists"], ARTIST_FIELDS).decode())))
        self.assertEqual(csv_rows[0]["artist_name"], "Example Artist")

    def test_empty_input(self):
        self.assertEqual(transform({"items": []}), {"album": [], "artists": [], "songs": []})


if __name__ == "__main__":
    unittest.main()
