"""Candidate-only local credential setup. Never print the credential or send a request."""
from paths import DATA_ROOT, REPO_ROOT
import argparse,getpass,os,stat,sys,tempfile
from pathlib import Path
KEY_FILE=DATA_ROOT/'local-auth/deepseek.key'

def validate(value):
    if not isinstance(value,str) or not value or len(value)>4096 or any(c.isspace() for c in value):
        raise ValueError('Key为空、过长或含空白；未保存。')
    return value

def checked_path(path):
    path=Path(path)
    if any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('拒绝符号链接凭据路径。')
    return path

def key_path(root,agent_test=False,*,filename='deepseek.key'):
    folder='local-auth-agent-test' if agent_test else 'local-auth'
    return checked_path(Path(root)/folder/filename)

def remove(path=KEY_FILE):
    path=checked_path(path)
    if path.exists():
        path.unlink()

def store(value,path=KEY_FILE):
    value=validate(value);path=checked_path(path)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700);path.parent.chmod(0o700)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.stem+'-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:
            os.fchmod(f.fileno(),0o600);f.write(value);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def read(path):
    """Read an owner-only key without consulting or modifying the environment."""
    path=checked_path(path)
    if not path.exists():return None
    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)
    fd=os.open(path,flags)
    with os.fdopen(fd) as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600:
            raise ValueError('本地Key文件必须归当前用户所有且权限为600；未加载。')
        value=validate(f.read(4097))
    return value

def load(path=KEY_FILE):
    """Existing process environment wins; local file is loaded only when needed."""
    if os.environ.get('DEEPSEEK_API_KEY'):
        validate(os.environ['DEEPSEEK_API_KEY']);return True
    value=read(path)
    if not value:return False
    os.environ['DEEPSEEK_API_KEY']=value
    return True

if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Candidate本地Key配置；不调用模型。')
    ap.add_argument('action',choices=['configure','status','run'])
    ap.add_argument('script_args',nargs=argparse.REMAINDER)
    args=ap.parse_args()
    try:
        if args.action=='configure':
            if not sys.stdin.isatty():raise ValueError('请在你自己的交互式Terminal运行，Key不会回显。')
            first=getpass.getpass('粘贴 DeepSeek API Key（输入不显示）：')
            second=getpass.getpass('再粘贴一次确认（输入不显示）：')
            if first!=second:raise ValueError('两次输入不一致，未保存。')
            store(first);del first,second
            print('已保存到本机Candidate私有文件（权限600，Git忽略）。可以关闭Terminal；尚未发送API请求。')
        elif args.action=='status':
            print('AVAILABLE（未显示Key；未验证API）' if load() else 'NOT_CONFIGURED')
        else:
            if not load():raise ValueError('请先configure；没有调用模型。')
            if not args.script_args:raise ValueError('缺少要运行的本地脚本。')
            import runpy
            script=Path(args.script_args[0]).resolve()
            if not script.is_relative_to(REPO_ROOT):raise ValueError('只运行本Candidate目录内脚本。')
            sys.argv=args.script_args;runpy.run_path(str(script),run_name='__main__')
    except (ValueError,OSError):
        print('配置未完成：请确认两次输入相同且无空白，并使用本机Terminal；不会输出Key。',file=sys.stderr)
        sys.exit(2)
