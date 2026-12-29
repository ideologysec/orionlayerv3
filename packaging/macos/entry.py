"""Finder launcher. The bundle supplies the engine, the player supplies the game."""
import fcntl
import filecmp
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


def install_engine(engine, game):
    """Deploy alongside the LBXs, even on updates. Keep player config and mods."""
    def install(src, dst):
        if dst.is_file() and filecmp.cmp(src, dst, shallow=False):
            return
        with tempfile.TemporaryDirectory(dir=dst.parent) as scratch:
            candidate = Path(scratch) / dst.name
            shutil.copy2(src, candidate)
            candidate.replace(dst)

    for src in (engine.parent / 'data').rglob('*'):
        if src.is_file():
            dst = game / src.relative_to(engine.parent)
            dst.parent.mkdir(exist_ok=True, parents=True)
            if not dst.exists() or dst == game / 'data/base.zip':
                install(src, dst)
    install(engine, game / 'orion2re')


def choose_game(home, engine):
    from core import paths
    dest = home / 'game'
    if dest.exists():
        if not paths._has_marker(dest):
            raise ValueError(f'Incomplete game at {dest}. Back it up before repeating setup.')
        install_engine(engine, dest)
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
        for p in [staged, *staged.rglob('*')]:
            p.chmod(p.stat().st_mode | 0o200)
        install_engine(engine, staged)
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
    from core import paths
    from media_setup import prepare_media
    logfile = home / 'launcher.log'
    try:
        with logfile.open('ab') as log, (home / '.setup.lock').open('a') as lock:
            def run(script, *options):
                subprocess.run([sys.executable, script, *options], cwd=tree, check=True, stdout=log, stderr=subprocess.STDOUT)
            fcntl.flock(lock, fcntl.LOCK_EX)
            bundled = Path(sys._MEIPASS) / 'engine/orion2re'
            game = choose_game(home, bundled)
            engine = game / 'orion2re'
            os.environ.update(ORIONLAYER_ENGINE=str(engine), ORIONLAYER_GAME_DIR=str(game))
            paths.remember(str(engine), str(game))
            needs_pack = prepare_media(home, apple, run)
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
