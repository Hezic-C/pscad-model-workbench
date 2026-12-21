"""Check package structure and run offline regressions without connecting to PSCAD."""
import ast,hashlib,importlib.util,json,re,subprocess,sys,tempfile
from pathlib import Path
from urllib.parse import unquote

ROOT=Path(__file__).resolve().parents[1]
HASHES={'bi_frt.f90':'d94829e84c118c3c27748cdeacb370d05eac64e6f1cd3a87c9157774d9422587',
        'active_injection.f90':'16ab1f76a04787c6ff7b5ff32663acd01e584b0c057c6e0b24f32eae87fa1cd0'}

def check(ok,item):
    if not ok:raise ValueError(str(item))

def main():
    check(sys.version_info>=(3,10),'需要 Python 3.10+')
    check(list(ROOT.rglob('SKILL.md'))==[ROOT/'SKILL.md'],'入口文件不唯一')
    entry=(ROOT/'SKILL.md').read_text(encoding='utf8')
    check(entry.startswith('---\nname: pscad-model-workbench\ndescription: ') and '\n---\n' in entry[4:],'SKILL.md 入口异常')
    check('$pscad-model-workbench' in (ROOT/'agents/openai.yaml').read_text(encoding='utf8'),'缺少入口提示')
    links=0;files=0
    for f in ROOT.rglob('*'):
        if '__pycache__' in f.parts:continue
        check(not f.is_symlink() and ROOT in f.resolve().parents,f)
        if f.is_dir():continue
        files+=1;check(f.suffix in ('.md','.py','.json','.yaml','.f90') or f==ROOT/'assets/requirements.txt',f)
        text=f.read_text(encoding='utf-8-sig')
        if f.suffix=='.py':ast.parse(text,filename=str(f))
        if f.suffix=='.json':json.loads(text)
        if f.suffix=='.md':
            for link in re.findall(r'\]\(([^)]+)\)',text):
                if link.startswith(('https:','http:','#')):continue
                target=(f.parent/unquote(link.split('#')[0])).resolve()
                check(ROOT in target.parents and target.is_file(),f'{f.name}: {link}');links+=1
    for name,h in HASHES.items():
        check(hashlib.sha256((ROOT/'assets/fortran'/name).read_bytes()).hexdigest()==h,'样例源文件字节已变化: '+name)
    print(f'PASS: {files} files, {links} local links, 2 Fortran source fingerprints',flush=True)
    missing=[m for m in ('lxml','numpy','openpyxl','matplotlib') if not importlib.util.find_spec(m)]
    check(not missing,'缺少依赖 '+str(missing)+'，请检查 assets/requirements.txt')
    with tempfile.TemporaryDirectory() as tmp:
        for suite in ('selftest.py','batch_selftest.py','controller_selftest.py'):
            subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'scripts'/suite)],cwd=tmp,check=True,timeout=120)
    print('PASS: all three offline suites. No PSCAD session or EMTDC solver was used.')

if __name__=='__main__':main()
