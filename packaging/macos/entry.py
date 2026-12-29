"""Finder launcher. The bundle is immutable; the player owns the engine and game."""
import fcntl
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile


def dispatch(args):
    """Run the project's Python child processes with the frozen interpreter."""
    if args[0] == '-c':
        sys.argv = ['-c', *args[2:]]
        sys.path.insert(0, os.getcwd())
        exec(compile(args[1], '<string>', 'exec'), {'__name__': '__main__'})
    elif args[0] == '-m':
        sys.argv = args[1:]
        sys.path.insert(0, os.getcwd())
        runpy.run_module(args[1], run_name='__main__', alter_sys=True)
    else:
        script = Path(args[0]).absolute()
        sys.argv = [str(script), *args[1:]]
        sys.path.insert(0, str(script.parent))
        runpy.run_path(str(script), run_name='__main__')


def apple(expression, message):
    script = 'on run argv\n' + expression + '\nend run'
    result = subprocess.run(['/usr/bin/osascript', '-e', script, message], capture_output=True, text=True)
    if result.returncode:
        if '(-128)' in result.stderr:
            raise SystemExit(0)
        raise RuntimeError(result.stderr.strip())
    return result.stdout.rstrip('\n')


def choose_game(home, engine):
    from core import paths
    existing = Path(paths.game_dir())
    inside_app = any(p.suffix.lower() == '.app' for p in (existing, *existing.parents))
    if not inside_app and paths._has_marker(existing) and (existing / 'data/base.zip').is_file():
        return existing
    dest = home / 'game'
    if dest.exists():
        if not paths._has_marker(dest) or not (dest / 'data/base.zip').is_file():
            raise ValueError(f'Incomplete game at {dest}. Back it up before repeating setup.')
        return dest
    source = os.environ.get('ORIONLAYER_GAME_SOURCE')
    if not source:
        choice = apple('button returned of (display dialog (item 1 of argv) buttons {"Cancel", "Game Folder", "GOG App"} default button "GOG App")', 'Select your own Master of Orion II installation. A writable copy will be made; the original is not modified.')
        picker = 'choose folder' if choice == 'Game Folder' else 'choose file of type {"com.apple.application-bundle"}'
        source = apple(f'POSIX path of ({picker} with prompt (item 1 of argv))', 'Select Master of Orion II')
    source = Path(source).resolve()
    if source.suffix.lower() == '.app':
        source = source / 'Contents/Resources/game'
    if not source.is_dir() or home.is_relative_to(source) or not paths._has_marker(source):
        raise ValueError('Select the game folder containing HESTRNGS.LBX or its GOG app.')
    with tempfile.TemporaryDirectory(dir=home) as scratch:
        staged = Path(scratch) / 'game'
        shutil.copytree(source, staged)
        if not (staged / 'data/base.zip').is_file():
            def copy_missing(src, dst):
                if not os.path.exists(dst):
                    shutil.copy2(src, dst)
            shutil.copytree(engine.parent / 'data', staged / 'data',
                            dirs_exist_ok=True, copy_function=copy_missing)
        for p in [staged, *staged.rglob('*')]:
            p.chmod(p.stat().st_mode | 0o200)
        staged.rename(dest)
    return dest


def main(args):
    sys.dont_write_bytecode = True
    if args and (args[0] in ('-m', '-c') or args[0].endswith('.py')):
        dispatch(args)
        return
    tree = (Path(sys._MEIPASS) / 'orionlayerv3').resolve()
    sys.path.insert(0, str(tree))
    home = Path.home() / 'Library/Application Support/OrionLayer'
    home.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('ORIONLAYER_DERIVED_DIR', str(home / 'derived'))
    # Do not depend on a CA file under the build runner's Python prefix.
    if Path('/etc/ssl/cert.pem').is_file():
        os.environ.setdefault('SSL_CERT_FILE', '/etc/ssl/cert.pem')
    from core import basepack, paths
    from tools import basepack as pack_tool
    logfile = home / 'launcher.log'
    try:
        with logfile.open('ab') as log, (home / '.setup.lock').open('a') as lock:
            def run(script, *options):
                subprocess.run([sys.executable, script, *options], cwd=tree, check=True, stdout=log, stderr=subprocess.STDOUT)
            fcntl.flock(lock, fcntl.LOCK_EX)
            engine = Path(paths.engine())
            if not engine.is_file():
                engine = Path(apple('POSIX path of (choose file with prompt (item 1 of argv))', 'Select your extension-enabled orion2re executable (with its data folder beside it).'))
            if not os.access(engine, os.X_OK) or not (engine.parent / 'data/base.zip').is_file():
                raise ValueError(f'Expected an executable and adjacent data/base.zip at {engine}.')
            game = choose_game(home, engine)
            # The native engine resolves LBX files relative to its executable,
            # not just its cwd. Deploy it beside the player's writable data.
            deployed = game / 'orion2re'
            if not deployed.exists():
                with tempfile.TemporaryDirectory(dir=game) as scratch:
                    candidate = Path(scratch) / 'orion2re'
                    shutil.copy2(engine, candidate)
                    candidate.rename(deployed)
            engine = deployed
            os.environ.update(ORIONLAYER_ENGINE=str(engine), ORIONLAYER_GAME_DIR=str(game))
            paths.remember(str(engine), str(game))
            needs_pack = bool(basepack.problems()) or pack_tool.outdated(basepack.base_dir())
            if needs_pack:
                apple('display dialog (item 1 of argv) buttons {"Cancel", "Download"} default button "Download"', 'Download the OrionLayer base pictures (about 1.9 GB)?')
            from tools import setup
            if (needs_pack or
                    any(not Path(p).exists() for _, _, p, _ in setup.STEPS) or
                    any(not Path(p).exists() for p, _, _ in setup.packaged_game())):
                run('tools/setup.py', '--packaged', '--extract')
            fcntl.flock(lock, fcntl.LOCK_UN)
            if args != ['--setup-only']:
                run('play.py', *(a for a in args if not a.startswith('-psn_')))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        message = f'{exc}\nLog: {logfile}'
        print(message, file=sys.stderr)
        if '--setup-only' not in args:
            apple('display alert "OrionLayer could not start" message (item 1 of argv) as critical', message)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
