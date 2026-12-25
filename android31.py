"""Local Android tools for approved CanhLichXe candidates."""
from pathlib import Path
import base64, hashlib, os, re, shutil, struct, subprocess, tempfile, time, xml.etree.ElementTree as ET
import sys
m=sys.modules['__main__'] if hasattr(sys.modules['__main__'],'branch_copy') else __import__('manager')
require=m.require
pkg='vn.canhlichxe.testv34'
variants={'TEST':('commercial',pkg),'Pro':('commercial','vn.canhlichxe.app'),'Admin':('admin','vn.zavipro.zavi_pro')}
# Allow importing unit-test helpers on Linux without a Windows LOCALAPPDATA.
# Android build/install commands below remain Windows-specific.
default_sdk = Path(os.environ.get('LOCALAPPDATA', str(Path.home()/'AppData/Local')))/'Android/Sdk' if os.name=='nt' else Path.home()/'Android/Sdk'
sdk=Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT') or default_sdk)
adb=sdk/'platform-tools/adb.exe'

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def run(*args,cwd=None,timeout=40,log=None,env=None):
    env=env or {k:v for k,v in os.environ.items() if not k.upper().startswith(('CLX_','ZAVI_','ORG_GRADLE_PROJECT_'))}
    from process_runner import run as run_tree
    r=run_tree(args,cwd=cwd,env=env,timeout=timeout,combined=True,label='Android',progress=m.emit_progress)
    text=r.stdout.decode('utf8','replace').strip()
    if log:
        with log.open('a',encoding='utf8') as f:f.write(text+'\n')
    require(r.returncode==0,text[-1300:] or 'Lệnh Android thất bại')
    return text

def devices():
    return [dict(serial=row[0],state=row[1],model=next((x[6:] for x in row if x.startswith('model:')),''))
            for line in run(adb,'devices','-l').splitlines() if len(row:=line.split())>=2 and row[1] in ('device','offline','unauthorized')]

def tool(name):
    tools=list((sdk/'build-tools').glob('*/'+name))
    require(tools,'Chưa có Android Build Tools.')
    return max(tools,key=lambda f:tuple(map(int,re.findall(r'\d+',f.parent.name))))

def verify_apk(apk,edition):
    meta=run(tool('aapt.exe'),'dump','badging',apk)
    require(meta.startswith("package: name='"+variants[edition][1]+"' ") and "'arm64-v8a'" in meta,'Sai gói hoặc ABI.')
    require('sharedUserId' not in run(tool('aapt.exe'),'dump','xmltree',apk,'AndroidManifest.xml'),'Không dùng UID chung.')
    run(tool('apksigner.bat'),'verify',apk)
    if edition=='TEST':
        require("application-label:'CanhLichXe TEST 3.4'" in meta,'Nhãn TEST không đúng.')
    return digest(apk)

def configure(w,edition):
    f=w/'android/app/build.gradle.kts'
    code=f.read_text(encoding='utf8')
    require('vn.canhlichxe.app' in code and 'vn.zavipro.zavi_pro' in code,'Cần cấu hình CanhLichXe.')
    if edition=='TEST':
        for pattern,value in [(r'applicationId = .*','applicationId = "'+pkg+'"'),(r'manifestPlaceholders\["appDisplayName"\] = .*','manifestPlaceholders["appDisplayName"] = "CanhLichXe TEST 3.4"')]:
            code,count=re.subn('(?m)^( +)'+pattern+'$',lambda x:x[1]+value,code)
            require(count==1,'Không xác định được cấu hình TEST.')
        settings=w/'lib/presentation/screens/settings/settings_screen.dart'
        text=settings.read_text(encoding='utf8')
        text,count=re.subn(r'ProUpdateTile\(controller:\s*controller\),',"const ListTile(title: Text('CanhLichXe TEST 3.4'), subtitle: Text('Bản kiểm thử độc lập')),",text)
        require(count==1,'Không xác nhận được mục cập nhật TEST.')
        settings.write_text(text,encoding='utf8')
    f.write_text(code,encoding='utf8')
    version=re.search(r'(?m)^version:\s*(\d+\.\d+\.\d+)\+(\d+)',(w/'pubspec.yaml').read_text(encoding='utf8'))
    require(version,'Thiếu version trong pubspec.')
    flutter=shutil.which('flutter')
    require(flutter,'Thiếu Flutter.')
    local='flutter.sdk='+Path(flutter).parent.parent.as_posix()+'\nsdk.dir='+sdk.as_posix()+'\nflutter.versionCode='+version[2]+'\nflutter.versionName='+version[1]+('-test34' if edition=='TEST' else '')+'\n'
    (w/'android/local.properties').write_text(local,encoding='utf8')

def build(p,edition):
    require(edition in variants,'Chọn TEST, Pro hoặc Admin.')
    src=Path(p['workspace'])
    out=src.parent/'apk'/p['candidate'][:10]/edition
    out.mkdir(parents=True,exist_ok=True)
    log=out/'gradle.log'
    cache=Path(os.environ.get('GRADLE_USER_HOME',Path.home()/'.gradle'))
    prop=(src/'android/gradle/wrapper/gradle-wrapper.properties').read_text()
    dist=re.search(r'/(gradle-[\d.]+-(?:all|bin))\.zip',prop)
    require(dist,'Không nhận ra phiên bản Gradle.')
    gradle=next((cache/'wrapper/dists'/dist[1]).rglob('gradle.bat'),None)
    require(gradle,'Cần Gradle đã lưu trên máy cho '+dist[1])
    env={k:v for k,v in os.environ.items() if k.upper() in 'PATH PATHEXT SYSTEMROOT WINDIR LOCALAPPDATA APPDATA USERPROFILE HOME HOMEPATH HOMEDRIVE COMSPEC PROGRAMFILES PROGRAMFILES(X86) PROGRAMDATA JAVA_HOME ANDROID_HOME ANDROID_SDK_ROOT PUB_CACHE GRADLE_USER_HOME LANG'.split()}
    with tempfile.TemporaryDirectory(prefix='v34-',dir=cache,ignore_cleanup_errors=True) as temp:
        env.update(TMP=temp,TEMP=temp,CI='true',JAVA_TOOL_OPTIONS='"-Djdk.net.unixdomain.tmpdir='+temp+'"')
        w=Path(temp)/'src'
        m.snapshot(src,w,m.scan(src)[0])
        flutter=shutil.which('flutter')
        require(flutter,'Thiếu Flutter.')
        run(flutter,'pub','get','--offline',cwd=w,timeout=140,env=env,log=log)
        configure(w,edition)
        flag=base64.b64encode(('ZAVI_EDITION='+variants[edition][0]).encode()).decode()
        run(gradle,'--no-daemon','--offline','--max-workers=2',':app:assembleRelease','-PclxProduction=false','-Ptarget-platform=android-arm64','-Pdart-defines='+flag,cwd=w/'android',timeout=900,env=env,log=log)
        apk=w/'build/app/outputs/apk/release/app-release.apk'
        sha=verify_apk(apk,edition)
        saved=out/('CanhLichXe-'+edition+'-'+sha[:10]+'.apk')
        shutil.copyfile(apk,saved)
    info=dict(file=str(saved),sha=sha,edition=edition,commit=p['candidate'],log=str(log))
    return dict(artifacts={**p.get('artifacts',{}),edition:info})

def inspect_ui(data,width,height):
    view=ET.fromstring(data[data.index('<?xml'):data.rindex('</hierarchy>')+12])
    nodes=[x for x in view.iter('node') if x.get('package')==pkg]
    labels=[x for x in nodes if x.get('text') or x.get('content-desc')]
    issues=[]
    if not labels:issues.append('Không tìm thấy nội dung đọc được của TEST.')
    for node in labels:
        rect=list(map(int,re.findall(r'-?\d+',node.get('bounds',''))))
        if len(rect)!=4 or not (0<=rect[0]<rect[2]<=width and 0<=rect[1]<rect[3]<=height):
            issues.append('Phần tử có khung bất thường.')
        if re.search('RenderFlex overflowed|ErrorWidget|Unhandled Exception',node.get('text','')+node.get('content-desc','')):
            issues.append('Phát hiện lỗi Flutter trên màn hình.')
    return dict(elements=len(labels),issues=list(dict.fromkeys(issues)),width=width,height=height)

def perform(p,d):
    op=d['op']
    if op=='build':return build(p,d['edition'])
    serial=d['serial']
    require(any(x['serial']==serial and x['state']=='device' for x in devices()) and re.fullmatch('[a-zA-Z0-9_.:-]+',serial),'Thiết bị chưa sẵn sàng.')
    def call(*a):return run(adb,'-s',serial,*a,timeout=120)
    def shell(*a):return call('shell',*a)
    require(shell('am','get-current-user')=='0','Chỉ hỗ trợ người dùng Android chính.')
    def installed():
        path=shell('pm','path',pkg).removeprefix('package:')
        require(re.fullmatch('/data/app/[A-Za-z0-9_~=/.-]+/base.apk',path),'Không xác định được APK TEST.')
        return shell('sha256sum',path).split()[0]
    item=p.get('artifacts',{}).get('TEST')
    require(item and item['commit']==p['candidate'],'Hãy build TEST từ đúng nhánh.')
    apk=Path(item['file'])
    require(verify_apk(apk,'TEST')==item['sha'],'APK TEST đã đổi.')
    if op=='install':
        require(d.get('edition')=='TEST' and d.get('sha')==item['sha'],'Chỉ cài đúng TEST đã duyệt.')
        exists='package:'+pkg in shell('pm','list','packages','-u').splitlines()
        if exists:
            require(installed() in (p.get('deviceHashes',{}).get(serial),item['sha']),'Không ghi đè gói không thuộc dự án.')
        result=call('install',*(['-r'] if exists else []),'--user','0',apk)
        require('Success' in result and installed()==item['sha'],'Không xác nhận được cài đặt.')
        return dict(deviceHashes={**p.get('deviceHashes',{}),serial:item['sha']},installed=dict(serial=serial,sha=item['sha'],at=m.stamp()))
    require(installed()==item['sha'],'Bản trên máy khác APK được duyệt.')
    if op=='launch':
        shell('input','keyevent','KEYCODE_WAKEUP')
        result=shell('am','start','-W','--user','0','-n',pkg+'/vn.zavipro.zavi_pro.MainActivity')
        require('Status: ok' in result,'Không khởi động được TEST.')
        time.sleep(3)
        require(shell('pidof',pkg),'Tiến trình đã dừng.')
        return dict(launch=result[:500])
    def foreground():
        require(any('mCurrentFocus=' in x and ' '+pkg+'/' in x for x in shell('dumpsys','window').splitlines()),'Mở TEST và đóng hộp thoại quyền trước khi chụp.')
    foreground()
    xml=call('exec-out','uiautomator','dump','/dev/tty')
    foreground()
    from process_runner import run as run_tree
    shot=run_tree([adb,'-s',serial,'exec-out','screencap','-p'],timeout=20,label='Android capture')
    require(shot.returncode==0,'ADB capture failed.')
    png=shot.stdout
    foreground()
    require(png.startswith(b'\x89PNG') and len(png)<16000000,'Ảnh không hợp lệ.')
    report=inspect_ui(xml,*struct.unpack('>II',png[16:24]))
    path=apk.parent/('ui-'+str(time.time_ns())+'.png')
    path.write_bytes(png)
    return dict(visual={**report,'at':m.stamp(),'file':str(path),'sha':item['sha'],'serial':serial})
