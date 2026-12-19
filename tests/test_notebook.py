"""Run with python -m unittest discover -s tests. No cloud credentials required."""
import json
from pathlib import Path
import unittest

class NotebookTests(unittest.TestCase):
    def test_environment_configuration_and_clean_outputs(self):
        nb = json.loads((Path(__file__).resolve().parents[1] / 'Spotify.ipynb').read_text())
        cells = [c for c in nb['cells'] if c['cell_type'] == 'code']
        self.assertTrue(cells)
        source = '\n'.join(''.join(c['source']) for c in cells)
        self.assertIn('SPOTIPY_CLIENT_ID', source)
        self.assertIn('SPOTIPY_CLIENT_SECRET', source)
        self.assertTrue(all(not c['outputs'] for c in cells))

if __name__ == '__main__':
    unittest.main()
