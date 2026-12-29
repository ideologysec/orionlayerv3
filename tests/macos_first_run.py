"""Exercise the public app's file provisioning without a GUI or game assets."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging/macos')]
from entry import choose_game


class Provisioning(unittest.TestCase):
    def test_retry_uses_player_copy_and_preserves_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'player'
            home.mkdir()
            gog = root / 'Master of Orion II.app'
            source = gog / 'Contents/Resources/game'
            (source / 'data').mkdir(parents=True)
            (source / 'HESTRNGS.LBX').touch()
            (source / 'data/user.cfg').write_text('original')
            engine = root / 'installation/orion2re'
            (engine.parent / 'data').mkdir(parents=True)
            engine.write_bytes(b'first engine')
            (engine.parent / 'data/base.zip').touch()
            (engine.parent / 'data/user.cfg').write_text('vendor')
            with patch.dict(os.environ, ORIONLAYER_GAME_SOURCE=str(gog),
                            ORIONLAYER_GAME_DIR=str(root / 'not-installed')):
                game = choose_game(home, engine)
                self.assertEqual((game / 'data/user.cfg').read_text(), 'original')
                self.assertTrue((game / 'data/base.zip').is_file())
                self.assertFalse((source / 'data/base.zip').exists())
                (game / 'data/user.cfg').write_text('custom')
                (game / 'SAVE1.GAM').write_bytes(b'save')
                engine.write_bytes(b'updated engine')
                self.assertEqual(choose_game(home, engine), game)
                self.assertEqual((game / 'data/user.cfg').read_text(), 'custom')
                self.assertEqual((game / 'SAVE1.GAM').read_bytes(), b'save')
                self.assertEqual((game / 'orion2re').read_bytes(), b'updated engine')


if __name__ == '__main__':
    unittest.main()
