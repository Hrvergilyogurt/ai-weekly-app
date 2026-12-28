"""Exercise real HTML, chart controls, the temporary 29-article issue and its archive."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from scripts.gen import common
from scripts.gen.render.issue_pdf import _chrome_bin, build_html, render_issue_pdf
from scripts.gen.render.tests.test_reading_class import approved, DAY
from scripts.reading import site

ROOT=common.ROOT


def browser(out,tmp):
    harness="""<script>
    window.addEventListener('load',()=>{
      const $=q=>document.querySelector(q);
      const check=(ok,msg)=>{if(!ok){document.body.dataset.error=msg;throw Error(msg)}};
      check(document.documentElement.scrollWidth<=innerWidth+1,'width');
      if($('.catalog')){
        $('.filters button[data-topic="芯片制造"]').click();
        check(document.querySelectorAll('.entry:not([hidden])').length===2,'filter');
        $('.filters button[data-topic=""]').click();
        check(document.querySelectorAll('.entry:not([hidden])').length>=5,'reset');
      } else if($('#swiss')){
        const change=(id,v)=>{let el=$(id);el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));};
        const gap=v=>check($('#gap').textContent==='本地订单缺口 '+v+' 亿瑞郎','allocation '+v);
        check([...document.querySelectorAll('figure img')].filter(x=>x.naturalWidth===720).length===2,'two figures');
        gap(0.5);change('#ceiling',2);gap(0);$('#restart').click();gap(0.5);
        change('#budget',3.5);gap(0);change('#budget',1);gap(1.5);
        check($('#interpret').textContent.includes('新增缺口 1 亿'),'counterfactual');
        change('#budget',0);gap(1.5);change('#held',4);
        check($('#readout').textContent.includes('超限'),'limit');
        check(document.querySelectorAll('figure .aiw-expand').length===2,'zoom controls');
        for(const button of document.querySelectorAll('figure .aiw-expand')){
          button.click();
          check($('dialog[open] img').alt===button.closest('figure').querySelector('img').alt,'zoom');
          $('dialog[open] [data-exit]').click();
        }
      } else if($('#model')){
        check($('#saving').textContent==='24,000','default saving');
        $('#minutes').value=30;
        $('#minutes').dispatchEvent(new Event('input',{bubbles:true}));
        check($('#saving').textContent==='9,000','partial delay');
        $('#reset').click();
        check($('#saving').textContent==='24,000' && $('#decision').textContent.includes('6'),'reset');
      } else if($('#records')){
        const query=$('input[type=search]');
        query.value='DoorDash';
        query.dispatchEvent(new Event('input'));
        check(document.querySelectorAll('article:not([hidden])').length>=1 && !$('#weights').hidden,'watch search');
        $('button[data-group="税费提案"]').click();
        check(!$('#empty').hidden,'combine filters');
        query.value='';
        query.dispatchEvent(new Event('input'));
        check(!$('#token').hidden && $('#weights').hidden,'watch reset');
      } else {
        check($('figure img').naturalWidth>0 && $('.refs a') && $('.text section'),'graphic');
        if($('.lab')){
          const cap=$('.lab').dataset.calc==='capacity';
          const control=document.querySelectorAll('.lab input')[cap?0:3];
          control.value=cap?2:8;
          control.dispatchEvent(new Event('input',{bubbles:true}));
          check(cap?$('.big').textContent.includes('7.2'):$('.explain').textContent.includes('6.2%'),'update');
          $('.lab button').click();
          check(cap?$('.big').textContent.includes('5.4'):$('.explain').textContent.includes('10.1%'),'reset');
        }
        $('.aiw-expand').click();
        check($('dialog[open]') && $('dialog img').alt,'reader');
        $('dialog [data-exit]').click();
      }
      document.body.dataset.passed='ok';
    });</script>"""
    for path in sorted(out.rglob('index.html')):
        path.write_text(path.read_text('utf8').replace('</body>',harness+'</body>'),'utf8')
        for width in (390,1280):
            run=subprocess.run([_chrome_bin(),'--headless','--disable-gpu','--no-first-run',
                '--disable-background-networking','--user-data-dir='+str(tmp/'profile'),
                f'--window-size={width},860','--virtual-time-budget=3000','--dump-dom',path.as_uri()],
                capture_output=True,text=True,timeout=40,check=True)
            body=run.stdout.partition('<body')[2].partition('>')[0]
            assert 'data-passed="ok"' in body,(width,path.name,path.parent.name,body[:160],run.stderr[-210:])
        print('Desktop + mobile OK',path.parent.name,flush=True)


def magazine(tmp):
    lesson,*_=approved(tmp)
    old=json.loads((ROOT/'assets/blob/e7dcc2909e532c9bea41c567d46b5715.json').read_text('utf8'))
    old.update(day=DAY,no=12)
    old['articles'].insert(next(i+1 for i,a in enumerate(old['articles']) if a['section']=='图表精选'),lesson)
    assert not common.validate_against_schema('issue',old)
    for asset in ('mast-subset.woff2','fonts'):
        if (ROOT/'assets'/asset).exists():(tmp/'assets'/asset).symlink_to(ROOT/'assets'/asset)
    for f in (ROOT/'assets/blob').iterdir():
        if f.suffix.lower() in {'.jpg','.png','.svg','.webp','.jpeg'} and not (tmp/'assets/blob'/f.name).exists():
            (tmp/'assets/blob'/f.name).symlink_to(f)
    key='a'*32
    src=tmp/'assets/blob'/f'{key}.json'
    common.save_json(src,old)
    html=build_html(old,repo_root=tmp)
    assert lesson['title'] in html and lesson['figures'][0]['url'].split('/')[-1]+'.svg' in html
    assert '1200 ÷ 80 = 15 元/件' in html
    info=render_issue_pdf(src,tmp/'test.pdf',repo_root=tmp)
    assert info['pages']>10 and info['sizeBytes']>100000
    print('PDF proof',len(old['articles']),'articles',info['pages'],'pages',flush=True)
    common.save_json(tmp/f'data/issues/{DAY}.json',dict(no=12,day=DAY,contentAsset=key))
    for name in ['data/reading','scripts','reference']:
        (tmp/name).symlink_to(ROOT/name)
    out=tmp/'reading'
    site.build(out,tmp)
    web=json.loads((ROOT/'data/reading/web.json').read_text('utf8'))
    assert len(list(out.glob('*/index.html')))==6+len(web)
    assert (out/'service-recovery/index.html').is_file()
    assert lesson['title'] in (out/'index.html').read_text('utf8')
    browser(out,tmp)


if __name__=='__main__':
    with TemporaryDirectory() as d:
        tmp=Path(d)
        assert len(list((ROOT/'docs/reading').glob('*/index.html')))>=5
        magazine(tmp)
        watch=tmp/'check-watch'
        from scripts.reading import regulation
        regulation.build(ROOT,watch)
        browser(watch,tmp)
