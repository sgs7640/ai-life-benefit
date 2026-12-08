import json, pathlib, datetime, subprocess, tempfile
p=pathlib.Path('public')
for f in ['index.html','sw.js','manifest.json','icon-192.png','icon-512.png']:
    assert (p/f).stat().st_size>0, f
m=json.loads((p/'manifest.json').read_text()); assert m['name']=='AI 생활혜택'
s=(p/'index.html').read_text(); assert all("['"+x+"'," in s for x in ['benefit','saving','goods','fuel','phone','housing','travel','card','tax','insurance','energy'])
with tempfile.TemporaryDirectory() as d:
    js=pathlib.Path(d)/'app.js'; js.write_text(s.split('<script>')[1].split('</script>')[0]); subprocess.run(['node','--check',str(js)],check=True)
subprocess.run(['node','--check',str(p/'sw.js')],check=True)
(p/'status.json').write_text(json.dumps({'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'note':'파일 및 JS 문법 점검 완료 (실시간 데이터 미연동)'},ensure_ascii=False))
