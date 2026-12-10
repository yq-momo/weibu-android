from pathlib import Path
import shutil
root=Path(__file__).resolve().parent;dest=root/'android/app/src/main';p=dest/'python';a=dest/'assets';p.mkdir(parents=True,exist_ok=True);a.mkdir(parents=True,exist_ok=True)
for f in (root/'modules').glob('*.py'):shutil.copy(f,p/f.name)
shutil.copy(root/'server.py',p/'server.py');(a/'index.html').write_text((root/'frontend/index.html').read_text().replace('</body>','<script>'+(root/'modules/chat_queue_ui.js').read_text()+'</script></body>'));shutil.copy(root/'weibu-v0.10.sqlite',a/'weibu-seed.sqlite')

shutil.copy(root/'release-channel.json',a/'release-channel.json')
