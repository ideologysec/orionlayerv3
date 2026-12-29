"""Select downloads before changing media or recording a preference."""


def prepare_media(home, apple, run):
    from core import basepack
    from tools import basepack as pack_tool, films

    needs_pack = bool(basepack.problems()) or pack_tool.outdated(basepack.base_dir())
    preference = home / 'ambassador-films.choice'
    try:
        choice = preference.read_text(encoding='ascii').strip()
    except FileNotFoundError:
        choice = None

    missing = {}
    if choice != 'Without Films':
        missing = {race: asset['size'] for race, asset in films.listing()['races'].items()
                   if not films.installed(race)}
    pack_message = ('The required base pictures need a download (up to about 1.9 GB).'
                    if needs_pack else 'The required base pictures are already installed.')
    if missing and choice not in ('With Films', 'Without Films'):
        choice = apple('button returned of (display dialog (item 1 of argv) buttons '
                       '{"Cancel", "Without Films", "With Films"} default button "Without Films" cancel button "Cancel")',
                       f'{pack_message}\n\nAlso download all missing ambassador films '
                       f'({sum(missing.values()) / 1e6:.0f} MB)? Without films, audiences show still pictures.')
        if choice not in ('With Films', 'Without Films'):
            raise SystemExit(0)
        preference.write_text(choice + '\n', encoding='ascii')
    elif needs_pack:
        apple('display dialog (item 1 of argv) buttons {"Cancel", "Download"} '
              'default button "Download" cancel button "Cancel"', pack_message)

    # Finish films first: a later film failure must not hide a successful
    # pack change from the caller that regenerates derived artwork.
    if choice == 'With Films' and missing:
        run('tools/films.py', *missing)
    if needs_pack:
        run('tools/basepack.py', 'fetch')
    return needs_pack
