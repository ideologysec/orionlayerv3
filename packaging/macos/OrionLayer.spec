import ast
from importlib.metadata import distribution
import os
from pathlib import Path
import subprocess
import sys
import sysconfig

here = Path(SPECPATH).resolve()
root = here.parents[1]
# Restrict both membership and file types: a developer checkout can contain
# extracted JSON, LBXs, media, release downloads and entire private installs.
manifest = os.environ.get('ORION_TRACKED_FILES')
tracked = (Path(manifest).read_bytes() if manifest else
           subprocess.check_output(['git', '-C', str(root), 'ls-files', '-z']))
fixed = {'play.py', 'main.py', 'settings.json', 'basepack.json', 'films.json',
         'LICENSE', 'NOTICE.md', 'doc/CREDITS.md', 'assets/shared/fonts/OFL.txt',
         'assets/shared/fonts/Aldrich-Regular.ttf', 'screens/main_menu/assets/credits.txt',
         'mods/example_mod/screens/main_menu/assets/credits.txt'}
code = {'core', 'screens', 'tools', 'launcher', 'mods'}
config = {'assets', 'screens', 'mods', 'graphics_mods'}
external = sys.stdlib_module_names | {'pygame', 'PIL', 'numpy', 'scipy'}
imports = {'import tkinter.filedialog'}
stage = Path(os.environ['ORION_ENGINE_STAGE'])
datas = [(str(stage / 'engine/data'), 'engine/data'),
         (str(stage / 'licenses/orion2re'), 'licenses/orion2re')]
for raw in tracked.split(b'\0'):
    if not raw:
        continue
    rel = Path(os.fsdecode(raw))
    if rel.is_absolute() or '..' in rel.parts:
        raise ValueError(f'Expected a repository-relative path: {rel}')
    if not (str(rel) in fixed or (rel.parts[0] in code and rel.suffix == '.py')
            or (rel.parts[0] in config and rel.suffix == '.json')):
        continue
    src = root / rel
    if src.resolve(strict=True) != src or not src.is_file():
        raise ValueError(f'Expected a regular source file: {src}')
    datas.append((str(src), str(Path('orionlayerv3') / rel.parent)))
    if rel.suffix == '.py':
        for node in ast.walk(ast.parse(src.read_bytes(), filename=str(src))):
            if isinstance(node, ast.Import):
                imports.update('import ' + a.name for a in node.names
                               if a.name.split('.')[0] in external)
            elif (isinstance(node, ast.ImportFrom) and not node.level and node.module
                  and node.module != '__future__' and node.module.split('.')[0] in external):
                imports.add(ast.unparse(node))

# Include wheel notices (including bundled native-library notices) without
# shipping a second, importable copy of the installed distributions.
for name in ('pygame', 'Pillow', 'numpy', 'scipy', 'PyInstaller'):
    dist = distribution(name)
    for rel in dist.files or ():
        if '..' not in rel.parts and (rel.name.lower().startswith(('license', 'licence', 'copying', 'notice', 'copyright')) or 'licenses' in rel.parts):
            src = Path(dist.locate_file(rel))
            if src.is_file():
                datas.append((str(src), str(Path('licenses') / name / rel.parent)))
python_license = Path(sysconfig.get_path('stdlib')) / 'LICENSE.txt'
datas.append((str(python_license), 'licenses/Python'))

# Analyze imports used by the on-disk scripts without freezing the scripts
# again into PYZ. From-imports are significant to PyInstaller's hooks.
scan = Path(os.environ['ORION_BUILD_ROOT']) / 'import-scan'
scan.mkdir(parents=True, exist_ok=True)
(scan / '_orion_runtime_deps.py').write_text('\n'.join(sorted(imports)) + '\n')
a = Analysis([str(here / 'entry.py')], pathex=[str(scan)], datas=datas,
             binaries=[(str(stage / 'engine/orion2re'), 'engine')],
             hiddenimports=['_orion_runtime_deps'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='OrionLayer',
          console=False, target_arch='arm64', upx=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='OrionLayer')
app = BUNDLE(coll, name='OrionLayer.app', bundle_identifier='org.orionlayer.launcher',
             info_plist={'CFBundleDisplayName': 'OrionLayer', 'NSHighResolutionCapable': True,
                         'LSApplicationCategoryType': 'public.app-category.strategy-games'})
