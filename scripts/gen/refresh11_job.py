"""Run only from trusted main. Never execute code from an issue review PR."""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from . import refresh11 as f
from .common import ROOT, BJ_TZ

REPO = 'Hrvergilyogurt/ai-weekly-app'
TMP = Path(os.environ.get('RUNNER_TEMP', '/tmp'))
STAGE = TMP / 'issue11-staging'
STATE = TMP / 'issue11-state.json'
OUTPUT = TMP / 'issue11-download'


def git(*args, root=ROOT):
    return subprocess.check_output(['git', *map(str,args)],cwd=root,text=True).strip()


def api(path, body=None):
    cmd = ['gh','api','repos/'+REPO+'/'+path]
    if body is not None:
        cmd.extend(['--method','PATCH','--input','-'])
    return json.loads(subprocess.check_output(cmd, input=f.encoded(body) if body is not None else None))


def open_pr():
    pulls = api(f'pulls?state=open&base=main&head={REPO.split("/")[0]}:{f.BRANCH}')
    f.require(len(pulls)==1, '没有唯一的第11期审阅 PR，禁止新建或合并')
    pr = api('pulls/'+str(pulls[0]['number']))
    f.require(pr['head']['repo']['full_name']==REPO and pr['head']['ref']==f.BRANCH
              and pr['base']['ref']=='main' and pr['state']=='open'
              and not pr.get('merged') and not pr.get('auto_merge'), '审阅 PR 状态异常')
    return pr


def guard():
    f.require(os.environ['GITHUB_REPOSITORY']==REPO and os.environ['GITHUB_REF']=='refs/heads/main'
              and os.environ['GITHUB_EVENT_NAME'] in ('push','workflow_dispatch'), '只接受主分支')
    git('fetch','--no-tags','origin','refs/heads/main')
    sha=git('rev-parse','FETCH_HEAD')
    for path in [f.PLAN, f.RECORD]:
        f.require(git('rev-parse',f'{sha}:{path}')==git('rev-parse',f'HEAD:{path}'),'主分支复核版本已变化')
    f.require(not git('ls-tree',sha,'--',f.META), '已有正式期刊，停止')
    f.plan_ok(f.read(ROOT/f.PLAN))
    record=f.read(ROOT/f.RECORD)
    f.ready(record,dt.datetime.now(BJ_TZ))
    f.require(not any('__offline_test_only__' in e['url'] for check in record['checks'].values()
                      for e in check.get('evidence',[])), '拒绝模拟数据')
    f.require(re.fullmatch('[a-f0-9]{40}',record['refresh']['head']), '缺少审阅版本')
    return record,open_pr()


def build_review_docs(root):
    # Only rebuild the isolated review tree. Use main's trusted builder, not PR code.
    from scripts import build
    from functools import partial
    review_reading = partial(build.reading_site.build,root=root)
    with patch.multiple(build, ROOT=root, SRC=root/'source/site.html', DATA=root/'data',
                        ASSETS=root/'assets', OUT=root/'docs'), patch.object(build.reading_site,'build',review_reading):
        build.main()
    d=root/'docs'
    feed=f.read(d/'feed.json')
    rows=f.read(d/feed['files']['issues'])
    item=next(x['data'] for x in rows if x['id']==f.DAY)
    m=f.read(root/f.META)
    f.require(item==m,'审阅目录与索引不一致')
    for src,dst in [(m['contentAsset']+'.json','_blob/'+m['contentAsset']+'.json'),
                    (m['pdf']['id']+'.pdf','pdf/'+m['pdf']['name'])]:
        f.require((root/f.BLOBS/src).read_bytes()==(d/dst).read_bytes(),'审阅文件与 PDF 不一致')


def stage():
    record,pr=guard()
    h=pr['head']['sha']
    git('fetch','--no-tags','origin','refs/heads/'+f.BRANCH)
    f.require(git('rev-parse','FETCH_HEAD')==h,'审阅分支有新提交')
    f.require(not re.search('^120000 ',git('ls-tree','-r',h,'--','assets','data','docs','source'),re.M),'不接受符号链接')
    git('worktree','add','--detach',STAGE,h)
    f.plan_ok(f.read(STAGE/f.PLAN))
    receipt=STAGE/f.RECEIPT
    if receipt.exists():
        f.require(f.revision(record) in receipt.read_text('utf-8'), '已有不同复核版本，请人工核对')
        meta=f.read(STAGE/f.META)
        commit=h
    else:
        f.require(record['refresh']['head']==h, '审阅稿在复核期间被人工更新，重新读取再试')
        # No overwriting manual changes in derived site files or the PDF without its source.
        history=git('log','--first-parent','--format=%H','--diff-filter=A','--',f.META,root=STAGE).splitlines()
        f.require(history, '未找到审阅稿生成版本')
        changed=git('diff','--name-only',history[0],h,'--','docs',root=STAGE)
        f.require(not changed, '审阅目录有人工作业，停止自动重建')
        original=f.read(STAGE/f.META)
        oldpdf=STAGE/f.BLOBS/(original['pdf']['id']+'.pdf')
        f.require(oldpdf.is_file() and f.hashlib.md5(oldpdf.read_bytes()).hexdigest()==original['pdf']['id'],
                  '上午 PDF 已被单独编辑，请先对齐源稿')
        meta=f.refresh(STAGE,record,dt.datetime.now(BJ_TZ))
        build_review_docs(STAGE)
        git('add','-A','--',f.META,f.WEEK,f.PROOF,f.RECEIPT,f.BLOBS,'docs',root=STAGE)
        git('-c','user.name=AI Weekly Review','-c','user.email=github-actions[bot]@users.noreply.github.com',
            'commit','-m','第11期 · 复核后更新审阅稿、PDF 和校对报告（不发布）',root=STAGE)
        commit=git('rev-parse','HEAD',root=STAGE)
        f.require(git('rev-parse','HEAD^',root=STAGE)==h,'审阅基线不一致')
    _,_,sha=f.verify(STAGE,record)
    f.require(sha in receipt.read_text('utf-8') and sha in (STAGE/f.PROOF).read_text('utf-8')
              and meta['contentAsset'] in receipt.read_text('utf-8'),'报告与 PDF 版本不一致')
    OUTPUT.mkdir(exist_ok=True)
    shutil.copyfile(STAGE/f.BLOBS/(meta['pdf']['id']+'.pdf'),OUTPUT/'AI商业周刊-第11期-复核审阅版.pdf')
    shutil.copyfile(STAGE/f.PROOF, OUTPUT/'第11期-校对报告.md')
    (OUTPUT/'正文.json').write_bytes((STAGE/f.BLOBS/(meta['contentAsset']+'.json')).read_bytes())
    STATE.write_bytes(f.encoded(dict(before=h,commit=commit,number=pr['number'],sha=sha)))
    print('Review staged',commit,sha)


def deliver():
    state=f.read(STATE)
    record,pr=guard()
    commit=state['commit']
    url=os.environ['ARTIFACT_URL']
    f.require(url.startswith(f'https://github.com/{REPO}/actions/runs/'),'附件上传失败')
    f.require(pr['number']==state['number'] and pr['head']['sha']==state['before'],'人工更新，禁止覆盖')
    f.require(git('rev-parse','HEAD',root=STAGE)==commit and not git('status','--porcelain','--untracked-files=no',root=STAGE),
              '暂存版本变化')
    report=(STAGE/f.RECEIPT).read_text('utf-8')
    pid=f.read(STAGE/f.META)['pdf']['id']
    f.require(f.verify(STAGE,record)[2]==state['sha'],'待提交版本核验失败')
    f.pr_body(pr['body'] or '',REPO,commit,pid,url,report)
    if commit!=state['before']:
        git('push','origin',commit+':refs/heads/'+f.BRANCH,root=STAGE)
    # Re-read the description after push to retain editorial additions during rendering.
    path='pulls/'+str(pr['number'])
    current=open_pr()
    f.require(current['number']==pr['number'] and current['head']['sha']==commit,'审阅分支已变化，请重试')
    body=f.pr_body(current['body'] or '',REPO,commit,pid,url,report)
    if body!=current['body']:
        live=api(path)
        f.require(live['body']==current['body'] and live['head']['sha']==commit and live['state']=='open'
                  and not live.get('auto_merge'),'PR 正文或状态变化，禁止覆盖')
        api(path,dict(body=body))
    after=api(path)
    f.require(after['body']==body and after['head']['sha']==commit and after['state']=='open'
              and not after['merged'],'PR 下载入口回读失败')
    print('Review updated',after['html_url'],commit,url,state['sha'])


if __name__=='__main__':
    {'stage':stage,'deliver':deliver}[sys.argv[1]]()
