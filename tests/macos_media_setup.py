import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging/macos')]
from media_setup import prepare_media


class MediaSelection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.apple, self.run = Mock(), Mock()
        self.problems = self.enter_patch('core.basepack.problems', return_value=['missing'])
        self.enter_patch('tools.basepack.outdated', return_value=False)
        self.enter_patch('tools.films.listing', return_value={'races': {'alkari': {'size': 60_000_000}, 'darlok': {'size': 80_000_000}}})
        self.enter_patch('tools.films.installed', side_effect=lambda race: (self.home / race).is_dir())

    def enter_patch(self, name, **kwargs):
        p = patch(name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def prepare(self):
        return prepare_media(self.home, self.apple, self.run)

    def test_cancel_leaves_no_selection_or_download(self):
        self.apple.side_effect = SystemExit(0)
        with self.assertRaises(SystemExit):
            self.prepare()
        self.assertEqual(list(self.home.iterdir()), [])
        self.run.assert_not_called()

    def test_base_only_stays_offline_next_launch(self):
        self.apple.return_value = 'Without Films'
        self.assertTrue(self.prepare())
        self.run.assert_called_once_with('tools/basepack.py', 'fetch')
        self.problems.return_value = []
        self.assertFalse(self.prepare())
        self.assertEqual(self.apple.call_count, 1)
        self.assertEqual(self.run.call_count, 1)

    def test_partial_film_retry_uses_only_missing_races(self):
        self.problems.return_value = []
        self.apple.return_value = 'With Films'
        def partial(*args):
            (self.home / 'alkari').mkdir()
            raise RuntimeError('download failed')
        self.run.side_effect = partial
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.run.side_effect = None
        self.assertFalse(self.prepare())
        self.run.assert_called_with('tools/films.py', 'darlok')
        self.assertEqual(self.apple.call_count, 1)
        self.assertIn('140 MB', self.apple.call_args.args[1])


if __name__ == '__main__':
    unittest.main()
