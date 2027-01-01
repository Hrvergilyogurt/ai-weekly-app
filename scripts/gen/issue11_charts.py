"""第11期经编辑复核的预制图。只更新图包，不生成稿件/PDF，不改变计划或复核状态。
python -m scripts.gen.issue11_charts [--root PATH]
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, html, json, math
from pathlib import Path
from xml.etree import ElementTree as ET

DAY = '2027-01-02'
ROOT = Path(__file__).resolve().parents[2]
BG='#fbf8f2'; INK='#1b2f3d'; BLUE='#1c657a'; RED='#aa4a37'; GOLD='#a47831'; MUTED='#56656b'; LINE='#d8d4ca'; LIGHT='#e5eeec'
FONT='Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif'

def esc(s): return html.escape(str(s), quote=True)
def txt(x,y,s,size=28,color=INK,weight=400,anchor='start'):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{esc(s)}</text>'
def rect(x,y,w,h,fill,rx=0,stroke=None):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"'+(f' stroke="{stroke}"' if stroke else '')+'/>'
def line(x1,y1,x2,y2,c=LINE,w=2,dash=''):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{w}"'+(f' stroke-dasharray="{dash}"' if dash else '')+'/>'
def split(s,n=36):
    # Short authored strings, Chinese full-width limits; avoid cutting Latin words where practical.
    out=[]; buf=''; k=0
    for ch in str(s):
        cw=1 if ord(ch)>127 else .56
        if k+cw>n and buf:
            out.append(buf); buf='';k=0
        buf+=ch;k+=cw
    if buf: out.append(buf)
    return out
def multiline(x,y,s,size=28,color=INK,n=36,step=39,weight=400):
    return ''.join(txt(x,y+i*step,t,size,color,weight) for i,t in enumerate(split(s,n)))
def frame(title,subtitle,body,h,foot,tag):
    src=split(foot,58); height=h+42+len(src)*31
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="'+str(height)+'" viewBox="0 0 1200 '+str(height)+'" role="img">'
      +'<title>'+esc(title)+'</title><desc>'+esc(subtitle)+'</desc>'
      +rect(0,0,1200,height,BG)+rect(0,0,1200,8,BLUE)
      +f'<g font-family="{FONT}">'
      +txt(55,52,tag,25,BLUE,700)+txt(55,110,title,44,INK,700)
      +multiline(55,160,subtitle,27,MUTED,39,36)+body
      +line(55,h,1145,h)+''.join(txt(55,h+32+i*31,t,23,MUTED) for i,t in enumerate(src))
      +'</g></svg>')

def bars(rows,unit,maxv=None,y=237):
    # (label,value,formatted label,color). Zero baseline; direct labels.
    m=maxv or max(r[1] for r in rows)*1.06
    s=txt(55,y-34,unit,25,MUTED,600)
    for label,v,display,c in rows:
        s+=txt(55,y+34,label,30,INK,600)+rect(345,y+5,685,34,LIGHT,4)
        s+=rect(345,y+5,round(685*v/m,1),34,c,4)+txt(1138,y+34,display,30,INK,700,'end')
        y+=75
    return s,y+15
def cards(rows,y=224):
    # rows=(big label,left context,right evidence); equal-width rows, not numerical encoding.
    s=''
    for i,(head,left,right) in enumerate(rows):
        s+=rect(55,y,1090,115,'#ffffff',8,LINE)+rect(55,y,9,115,BLUE if i%2==0 else GOLD,3)
        s+=multiline(77,y+43,head,30,INK,11,36,700)
        s+=multiline(367,y+35,left,27,INK,14,34)
        s+=multiline(766,y+35,right,26,MUTED,13,33)
        y+=130
    return s,y+5
def matrix(headers,rows,y=220):
    s=rect(55,y,1090,56,INK,4)
    for x,t in zip((73,380,763),headers): s+=txt(x,y+37,t,27,'#ffffff',700)
    y+=61
    for i,row in enumerate(rows):
        rh=126
        s+=rect(55,y,1090,rh,('#ffffff' if i%2==0 else '#f0eee7'),3)
        for x,t,n in zip((73,380,763),row,(10,13,13)):
            s+=multiline(x,y+37,t,26,INK if x!=763 else MUTED,n,33,700 if x==73 else 400)
        y+=rh+6
    return s,y+9
def flow(headers,rows):
    # Same-size stages indicate sequence, not resource proportion.
    n=len(rows); gap=18; w=(1090-gap*(n-1))/n; y=228; body=''
    for i,(head,main,evidence) in enumerate(rows):
        x=55+i*(w+gap)
        body+=rect(x,y,w,303,'#ffffff',8,LINE)+rect(x,y,w,54,BLUE,5)
        body+=txt(x+13,y+36,head,26,'#ffffff',700)
        body+=multiline(x+13,y+91,main,25,INK,int((w-22)/26),33,600)
        body+=line(x+13,y+164,x+w-13,y+164)
        body+=multiline(x+13,y+201,evidence,24,MUTED,int((w-22)/25),32)
        if i<n-1:
            body+=line(x+w,y+151,x+w+gap,y+151,GOLD,3)
            body+=f'<path d="M{x+w+gap-7} {y+145} L{x+w+gap} {y+151} L{x+w+gap-7} {y+157}" fill="none" stroke="{GOLD}" stroke-width="3"/>'
    body+=txt(55,571,'等宽表示证据阶段，不代表容量比例、成本大小或已完成进度。',26,MUTED)
    return body,606

def workstack(base,ai):
    s=txt(55,220,'小时/组',27,MUTED,700)
    s+=txt(55,289,'原人工流程',29,INK,700)+rect(270,250,800,55,MUTED,3)+txt(1135,289,'10h',30,INK,700,'end')
    s+=txt(55,402,'AI辅助流程',29,INK,700)
    x=270
    for value,label,color in zip(ai,['初筛','证据复核','实验核验'],[BLUE,GOLD,RED]):
        w=800*value/base
        s+=rect(x,363,w,55,color,3)+txt(x+w/2,399,f'{label} {value}h',25,'white',600,'middle'); x+=w
    s+=rect(x,363,800*(base-sum(ai))/base,55,'#e4ebe5',3)+txt(1135,403,'9h',29,INK,700,'end')
    s+=txt(55,477,'净节约：1小时（10%）；尚未扣算力成本与固定开支。',27,INK,600)
    return s,512

def windows():
    # Both windows rebase independently at their starting observation. Log position, not areas.
    s=''; minv=.1; maxv=100
    def xpos(x0,v): return x0+125+(math.log10(v)-math.log10(minv))/(math.log10(maxv)-math.log10(minv))*365
    for x0,head,vals in [(55,'1月5日→11月23日',[('付费词元',52,'52×',BLUE),('周支出',8.4,'8.4×',GOLD),('混合均价',8.4/52,'−83.8%',RED)]),
                         (615,'10月5日→11月16日',[('付费词元',44/31,'+41.9%',BLUE),('周支出',7.6/8.2,'−7.3%',GOLD),('混合均价',(7.6/44)/(8.2/31),'−34.7%',RED)])]:
        s+=txt(x0,232,head,30,INK,700)
        for v in (.1,1,10,100):
            x=xpos(x0,v);s+=line(x,255,x,495,LINE,1,'5 5')+txt(x,528,f'{v:g}×',22,MUTED,400,'middle')
        for i,(label,v,d,c) in enumerate(vals):
            yy=296+i*77
            s+=txt(x0,yy+8,label,25,INK,600)+line(xpos(x0,1),yy,xpos(x0,v),yy,c,6)
            s+=f'<circle cx="{xpos(x0,v):.2f}" cy="{yy}" r="9" fill="{c}"/>'
            s+=txt(x0+500,yy-15,d,26,c,700,'end')
    s+=txt(55,585,'各窗起点=1；横轴为对数尺度。只含付费流量，非全市场收入。',26,MUTED)
    return s,616
def threshold():
    # price before=1, after=.42. Contribution break-even and recover baseline w fixed costs unchanged.
    s=txt(55,222,'原价=1；降价58%后价格=0.42；假设每词元变动成本不变',27,MUTED)
    s+=rect(55,252,1090,54,INK,4)
    for x,t in zip((73,366,638,918),('单位成本','收入持平','有正贡献','原贡献持平')):
        s+=txt(x,288,t,27,'white',700)
    for i,c in enumerate((0.10,.20,.30,.40,.42)):
        y=312+i*69
        s+=rect(55,y,1090,63,'#ffffff' if i%2==0 else '#efeee8',3)
        values=[f'{c:.2f}',f'{1/.42:.2f}×','是' if c<.42 else '否',f'{(1-c)/(.42-c):.2f}×' if c<.42 else '不可达']
        for j,(x,t) in enumerate(zip((73,366,638,918),values)):
            s+=txt(x,y+42,t,29,RED if j==3 and i>=3 else INK,700 if j==3 else 400)
    s+=multiline(55,695,'倍数以原用量为基准。若固定成本F>0，盈亏平衡用量=F/(0.42−c)；c≥0.42时无法靠增量覆盖正固定成本。',25,MUTED,45,34)
    return s,779

def make_defs(plan):
    defs=[]
    def add(n,title,subtitle,caption,kind,data,foot,indices=(),status='原件复核',extra=()):
        col=plan['columns'][n-1]
        refs=[col['sources'][i] for i in indices]+list(extra)
        defs.append(dict(articleNo=n,articleTitle=col['workingTitle'],section=col['section'],title=title,subtitle=subtitle,caption=caption,
            kind=kind,data=data,foot=foot,sources=refs,evidenceStatus=status))
    def B(n,title,sub,cap,rows,unit,foot,idx=(),status='原件复核',extra=()):
        add(n,title,sub,cap,'hbar',dict(rows=rows,unit=unit),foot,idx,status,extra)
    def M(n,title,sub,cap,headers,rows,foot,idx=(),status='本刊分析框架',extra=()):
        add(n,title,sub,cap,'flow' if n in (2,22,26) else 'matrix',dict(headers=headers,rows=rows),foot,idx,status,extra)
    B(2,'担保上限集中在SB Energy','截至2026年10月25日｜最大名义敞口1,180亿美元','英伟达10-Q附注10：三项最大名义担保敞口合计1,180亿美元，SB Energy占约89.0%；截至报告期未支付担保款，不是损失额，不与采购承诺相加。',
      [('SB Energy',1050,'1,050',BLUE),('电力与系统',95,'95',GOLD),('新云土地等',35,'35',MUTED)],'亿美元','来源：英伟达10-Q（FY27 Q3，附注10，第19页）；本刊计算占比。',(3,))
    M(2,'从建设到担保履约的四道关','SB Energy PORTS-Pike｜约4.25 GW IT负荷','根据英伟达10-Q，相关担保随租约开始而生效，前提是项目融资落实、建筑与电力设施完工并调试；实际担保付款另行判断。股权预付款、附条件私募与担保是不同事项。',
      ['环节','需看到的条件','证据'],[('融资','项目融资落实','融资与交割文件'),('建设','建筑、电力完工','调试及交付记录'),('租约起租','相关租约开始','起租证明及付款安排'),('担保履约','出现约定触发情形','实际代偿披露')],
      '资料：英伟达10-Q附注10；SB Energy S-1/A。流程为本刊梳理。',(3,4))
    add(7,'用量与支出，两扇观察窗','OpenRouter付费流量；端点按各窗起点分别归一','图V.11：1/5至11/23，用量52倍、支出8.4倍，推算均价−83.8%；10/5至11/16，用量31→44、支出8.2→7.6，均价−34.7%。端点为报告四舍五入值，表观弹性约2.17、0.82，不是因果估计。','windows',{},'来源：OpenRouter State of AI 2026，图V.11；均价=支出/用量。',(0,))
    add(7,'降价58%后，增量要多大？','单位经济压力测试｜本刊假设，不是企业实际成本','教学情景：价格由1降至0.42，原用量为1，固定成本不变。收入持平需2.38倍用量；单位变动成本为c，原贡献持平需(1−c)/(0.42−c)，适用c<0.42。单位成本≥新价格时不存在有限的正贡献恢复门槛。','threshold',{},'本刊推算｜单位变动成本须用企业实际数据替换，且未纳入获客与交付扩容。',(), '本刊情景测算')
    M(8,'两套远程算力管制的边界','现行EAR §744.24 与 S.6088 送签文本分别列示','现行§744.24涉及指定物项、已知用途、指定总部主体及超过1,200万汇总TPP的算力；S.6088送签稿另设单芯片门槛和成法后60日发规窗口，汇总门槛待主管部门制定。仅呈已送交和文本内容，法案处置以正式复核为准。',
      ['文本','覆盖或触发条件','状态与限制'],[('现行EAR','指定物项；已知用途；指定对象>1,200万汇总TPP','核关联数据中心、总部和例外'),('送签稿','TPP≥21,000；或DRAM带宽≥6,500 GB/s','12月21日送交总统'),('拟议终规','若相关条款成法，60日内发布远程许可终规','汇总门槛待主管机构确定')],
      '来源：Federal Register §744.24；GovInfo S.6088 §2 送签稿。',(2,3,4))
    B(9,'三次容量拍卖的可靠性缺口','PJM交付年度｜不是当期停电量','PJM披露2027/28约6,500 MW、2028/29约6,800 MW、2029/30为16,313 MW。最后一次拍卖采购131,466 MW UCAP、出清价337.83美元/MW·日。缺口按拍卖及拍卖外承诺容量与可靠性标准计算。',
      [('2027/28',6500,'约6,500',MUTED),('2028/29',6800,'约6,800',MUTED),('2029/30',16313,'16,313',RED)],'MW｜2029/30出清价337.83美元/MW·日','来源：PJM 2029/30 基础残余拍卖公告；前两期为公告所列约数。',(0,))
    B(10,'Cursor购买对价的商誉占比','SpaceX收购会计初步分配｜总额424.74亿美元','SEC报表：初步购买价424.74亿美元，其中商誉366.46亿、可辨认净资产公允价值58.28亿。商誉占约86.3%；不得等同现金支付或证明生态控制已成立。',
      [('商誉',366.46,'366.46',BLUE),('可辨认净资产',58.28,'58.28',GOLD)],'亿美元｜商誉占86.3%','来源：SpaceX Q3 2026 SEC报表 Acquisitions (Tables)，R47；占比本刊计算。',(), '原件复核',
      ({'label':'SpaceX SEC Acquisitions (Tables), R47','url':'https://www.sec.gov/Archives/edgar/data/1181412/000162828026066880/R47.htm','level':'企业披露'},))
    M(11,'从设备销售到算力租赁','区分硬件流、使用权与现金流的检验证据','本刊核验框架。仅分析商业模式与风险；媒体披露金额不得跨重合区间相加，不能从个别被告推断企业被起诉。',
      ['模式','重点证据','主要风险'],[('设备销售','发票、报关与终端用户声明','库存、回款'),('算力租赁','租户、合同、访问权限','利用率与续约'),('后续核验','许可范围、转租及资产去向','监管、折旧、违约')],
      '资料：第11期深度稿核查台账；本刊分析框架，不表示特定企业实际发生。')
    B(12,'ASML设备与服务收入须分开','Q3 2026｜合计净销售117亿欧元','ASML三季度净系统销售84亿欧元、Installed Base Management销售33亿欧元（含服务与现场选件）；均为公司披露约数。两项不可用于反推在华维修收入。',
       [('净系统销售',84,'84',BLUE),('存量装机管理',33,'33',GOLD)],'亿欧元','来源：ASML Q3 2026 Investor Presentation，第8、10页。',(0,))
    B(13,'AI半导体贡献博通六成营收','FY26 Q4｜季度总营收354.42亿美元','公司财报：AI半导体收入223亿美元，约占总收入62.9%；剩余收入131.42亿美元为本刊差额计算，包含其他半导体与软件。AI半导体不可等同于纯ASIC收入。',
      [('AI半导体',223,'223',BLUE),('其余收入',131.42,'131.42',MUTED)],'亿美元｜AI半导体占62.9%','来源：Broadcom FY26 Q4业绩公告，第1页；差额及占比为本刊计算。',(0,))
    M(14,'算力投资压力如何验证','先看资金，再看交付，最后看回款｜非预测评级','本刊监测框架：资本开支按现金流量表、信用利差同期限比较、工程进度及起租分别核验。观察事实与假设检验分栏，不从评级事件直接推断利差已经扩大。',
      ['环节','跟踪指标','原始证据'],[('投入','现金购建额、租赁承诺','现金流量表、附注'),('融资','同券或可比期限信用利差','交易记录、债券条款'),('交付','完工、通电、可用容量','工程交付、测试'),('回收','起租、收现、利用率','租赁条款与经营数据')],
      '来源：本刊跟踪框架；不是证券推荐或已观察到的因果关系。')
    B(15,'美光长期履约义务的确认窗口','截至2026年12月3日｜剩余履约义务约1,720亿美元','10-Q附注13：剩余履约义务对应交易价格约1,720亿美元，预计约四分之一在未来12个月确认，其余预计七年内确认。按25%近似拆分，非实际收入或单一合同期限。',
      [('未来12个月',430,'约430',BLUE),('其余预计七年内',1290,'约1,290',GOLD)],'亿美元｜按25%近似推算','来源：美光FY27 Q1 10-Q附注13；分项为本刊估算。',(0,))
    M(16,'云客户身份与算力访问核验','建议的操作流，不是某云厂商实际流程','本刊根据现行EAR §744.24和锁定议题构建审查建议。不得把企业倡议视为现行义务；实际许可要求须按物项、已知用途、指定主体、设施及例外判断。',
      ['场景','需查材料','保存记录'],[('申请','客户身份、总部及最终母公司','时间戳、声明'),('访问','设施关联、物项与许可范围','访问权限与用量'),('复审','主体、用途、容量变化','例外、申诉与复核')],
      '法规依据：EAR §744.24（2026-11-19）；其余为本刊建议。',(1,))
    M(17,'收购之后才是安全整合的检验','从交易阶段到客户付费｜不填未披露估值','本刊分析框架：交易须严分洽谈、签约、交割、产品集成。验证客户能否导出审计记录、是否重复采购外部复核；未取得交易原件不标确定阶段和估值倍数。',
      ['阶段','产品或交易证据','现金流检验'],[('签约','公告及交割条件','对价与资金来源'),('交割','正式交割披露','购买价分配'),('集成','权限、审计导出与合规接口','增购、留存、复核成本')],
      '来源：本刊编辑研究框架，不代表特定企业已经完成交易。')
    B(18,'π1物理任务时长的测试进展','Physical Intelligence自有测试｜50%任务进度阈值','PI官方报告：π0.5为8秒、π0.7为39秒、π1接近7分钟，图中以420秒上界示意。指标对应专家遥操作完成任务耗时的50%进度估计，不是实际无干预运行时长或商业成功率。路透援引知情人士称融资超过15亿美元、估值约206亿美元，未披露估值口径。',
      [('π0.5',8,'8秒',MUTED),('π0.7',39,'39秒',GOLD),('π1',420,'近7分钟',BLUE)],'秒｜π1取约数上界','来源：PI π1官方研究发布页（2026-12-16）；融资仅据路透消息。',(0,1),'原件复核＋媒体转述')
    M(19,'PJM调度者面对的三项权衡','以容量市场和可靠性为中心','依据PJM容量拍卖公告：负荷增长、资源减少、价格上限及容量认证等共同影响供给。人物所面临的政策与市场权衡为本刊梳理，不是其个人引语。',
      ['权衡','观察信号','需跟踪'],[('供电可靠性','需求与储备水平','新增负荷及可用资源'),('新增投资','价格上限与建设成本','供给项目融资'),('退役与替代','资源退出及容量认证','新增资源交付进度')],
      '资料：PJM 2029/30拍卖公告；Stu Bresler 的 Utility Dive 专栏。',(0,), '原件复核＋分析框架',
      ({'label':'PJM 2029/30拍卖公告','url':'https://insidelines.pjm.com/pjm-capacity-auction-underscores-urgent-need-for-new-electricity-supply/','level':'第三方可核实'},))
    # #20 与 #27 的词元图避免重复，#20 改成物理与经营证据的框架。
    M(20,'硬件至服务的五环核对','岁末运行指标｜五环分别核验，不合成任意指数','本刊监测框架。每个环节保留自身单位；不能将芯片供给、设备交付、用电、使用量与现金回收直接相除。',
      ['环节','物理或经营指标','证据原件'],[('制造/封装','投片、良率、交期','财报及产线披露'),('系统交付','交付、验收，卡或机架','订单及验收'),('供电','并网MW、用电量','电力与工程公告'),('使用','词元、利用率','调用统计'),('现金回收','回款、收入与现金流','合同、财报')],
      '来源：本刊分析框架；不填未经核验的年末行业读数。')
    M(21,'物理AI创业的工具链账本','整机、仿真、触觉工具的经济性分列','本刊分析框架。YC批次摘要未取得原文，因此不绘制公司数量和精确产业占比；仅说明三类企业应验证的交付和收入结构。',
      ['商业模式','重点交付物','成本与收入'],[('整机','真实任务运行','硬件、维护、部署'),('仿真','可复用场景与数据','训练、仿真订阅'),('触觉工具','数据采集与标注','传感器、数据许可')],
      '资料：锁定选题研究框架；不将摘要估计写成精确分布。')
    M(22,'园区从签约到实际用电','亚洲算力项目的四道证据｜容量不能混同','马来西亚9.7/6.1/1.5GW数据尚未取得国能或投行完整原件，暂不制成定量漏斗。签约、建成、并网和实际负载须在同一项目样本、同一时点与同一容量口径下比较。',
      ['阶段','取数口径','验真材料'],[('签约','签约容量，不是负载','供电协议、客户合同'),('建成','设施完工容量','工程、调试记录'),('并网','获准可用容量','并网与计量记录'),('运行','实际用电/负载','同窗口电表读数')],
      '本刊核验框架｜待取得原始国能数据及投行调研明细后再画比例。')
    B(23,'移动超节点集采拟中标份额','2026年12月15日候选公示｜七家份额合计100%','据候选公示转载逐家重算不含税报价×拟中标份额，合计约266.56亿元（媒体报道采购52,160卡）。12月20日中标结果另有公告；本图为12月15日拟中标份额，估算不等同签约总金额或已交付。',
      [('河南昆仑',21.05,'21.05%',BLUE),('华鲲振宇',17.54,'17.54%',BLUE),('宝德计算',15.79,'15.79%',BLUE),('百信信息',14.04,'14.04%',BLUE),('华启智慧',12.28,'12.28%',BLUE),('长江计算',10.53,'10.53%',BLUE),('神州鲲泰',8.77,'8.77%',BLUE)],'拟中标份额｜不含税报价加权估算约266.56亿元','来源：12月15日候选公示转载、12月20日中标结果转载；财新12月16日报道。',(1,2),'公示转载复核＋本刊推算',
      ({'label':'财新 12月16日：中国移动超节点集采','url':'https://companies.caixin.com/2026-12-16/102516073.html','level':'媒体转述'},))
    add(24,'药企AI提效必须扣除复核成本','假设一组靶点评估工时｜仅作教学演示','教学假设：人工原流程10小时，AI流程初筛3小时、证据复核4小时、补充实验核验2小时，总计9小时，净节约1小时；不得作为真实药企调查或实际ROI。','workstack',{'base':10,'ai':[3,4,2]},'本刊情景：3+4+2=9小时；真实案例须记录误报率、复核、实验与算力。',(), '本刊情景测算')
    M(25,'客服功能升级后的安全评估','是否涉及持续性情感互动，是首要分类条件','依据《人工智能拟人化互动服务管理暂行办法》第2、22条：非持续情感互动的智能客服不适用本办法；符合定义者依第22条判断安全评估，包含新增相关功能、重大变化、用户量等触发情形。退款等另核权限与相关法律，不代表豁免其他监管。',
      ['服务','产品核对','留存证据'],[('普通问答','是否仅解决客服问题','隐私、日志'),('执行退款','权限、复核与撤销','授权、操作日志'),('持续陪伴','第2条范围；第22条评估触发','安全评估报告及证据')],
      '来源：中国网信网，2026-04-10发布的暂行办法第2、22条；本刊产品自检框架。',(0,))
    M(26,'可编辑动画如何改变制作管线','OpenAI Animating worlds 研究预览｜非正式产品宣布','官方预览说明可创建并细化可编辑动画。本刊以传统流程对照AI辅助编辑流程；不引用未核实的成本降幅、机构采用率或生产效率百分比。',
      ['环节','传统管线','AI辅助时仍须核验'],[('场景设计','模型、材质、灯光','场景可编辑性、资产授权'),('动作制作','绑定、关键帧、模拟','动作控制与连续性'),('输出与修改','渲染、合成、返工','修改权、算力、质量检查')],
      '来源：OpenAI Animating worlds 官方研究预览；工作流比较为本刊分析。',(0,))
    B(27,'四大科技集团季度现金购建额','2026年7–9月｜集团全业务现金购建支出','逐家核原始现金流量表：亚马逊772.59亿、Alphabet 513.55亿、微软393.67亿、Meta 339.42亿美元；合计2,019.23亿美元。为购建物业及设备现金流出，不扣资产销售或补助，不含融资租赁本金，不是纯AI资本开支。',
      [('亚马逊',772.59,'772.59',BLUE),('Alphabet',513.55,'513.55',BLUE),('微软',393.67,'393.67',BLUE),('Meta',339.42,'339.42',BLUE)],'亿美元｜合计 2,019.23','来源：四家公司2026年7–9月财报现金流量表；本刊逐项重算。',(0,1,2,3))
    B(27,'国内日均词元调用量增长','国家数据局经新华社披露｜2026年6月、11月底','新华社报道：2026年6月日均500万亿词元，截至11月底超过1,200万亿。此为词元数量，不是请求次数；11月底柱按下限绘制，真实水平更高。',
      [('2026年6月',500,'500',MUTED),('2026年11月底',1200,'>1,200',BLUE)],'万亿词元/日｜11月底为下限','来源：国家数据局转载新华社，2026-12-26；未披露更精确的末期值。',(6,))
    return defs

def render_reviewed_markdown(pack):
    md=[f'# 《AI商业周刊》第11期｜编辑复核图表清单','',f'共 {len(pack["charts"])} 张逐篇绑定图；原32张图的历史文件仍保留。每周每日图表仍由原流程挂载。', '', '[一页可视化画廊](https://hrvergilyogurt.github.io/ai-weekly-app/precharts/)', '', '不改28篇锁定选题、截稿与发刊日；不生成正文、PDF、正式发布。','',
        '|图|稿号|栏目|图题|证据类别|','|---:|---:|---|---|---|']
    for i,c in enumerate(pack["charts"],1):
        b=c['url'].split('/')[-1]
        md.append(f'|{i}|{c["articleNo"]:02d}|{c["section"]}|[{c["title"]}](../../assets/blob/{b}.svg)|{c["evidenceStatus"]}|')
    md+=['','## 逐图原件和使用边界','']
    for i,c in enumerate(pack["charts"],1):
        md.extend([f'### {i:02d}. 稿号{c["articleNo"]:02d} · {c["title"]}',c['caption'],''])
        for s in c['sources']: md.append(f'- [{s["label"]}]({s["url"]}) · {s.get("level","")}')
        md.append('')
    return '\n'.join(md)+'\n'

def run(root=ROOT):
    p=root/'data/plans'; plan=json.loads((p/f'{DAY}.json').read_text())
    assert (plan['issueDay'],plan['issueNo'],plan['status'],len(plan['columns']))==(DAY,11,'locked',28)
    old=json.loads((p/f'{DAY}.charts.json').read_text())
    out=root/'assets/blob'; out.mkdir(parents=True,exist_ok=True)
    chart_rows=[]
    for i,d in enumerate(make_defs(plan),1):
        if d['kind']=='hbar': body,h=bars(**d['data'])
        elif d['kind']=='matrix': body,h=matrix(**d['data'])
        elif d['kind']=='flow': body,h=flow(**d['data'])
        elif d['kind']=='workstack': body,h=workstack(**d['data'])
        elif d['kind']=='windows': body,h=windows()
        elif d['kind']=='threshold': body,h=threshold()
        else: raise ValueError(d['kind'])
        svg=frame(d['title'],d['subtitle'],body,h,d['foot'],d['evidenceStatus'])
        ET.fromstring(svg)
        blob=hashlib.md5(svg.encode()).hexdigest()
        (out/f'{blob}.svg').write_text(svg,encoding='utf-8')
        chart_rows.append({k:d[k] for k in ('articleNo','articleTitle','section','title','caption','sources','evidenceStatus')} |
            dict(alt=d['subtitle'],file=f'pre-{DAY.replace("-","")}-{i:02d}.svg',url=f'/_blob/{blob}',type=d['kind'],kind='chart',span='wide',verify='ok(editorial-map,xml,nonempty)',data=d['data']))
    pack=dict(issueDay=DAY,generatedAt=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec='seconds'),
        total=len(chart_rows),weekDchartsCount=old.get('weekDchartsCount',0),mappingVersion=1,charts=chart_rows)
    (p/f'{DAY}.charts.json').write_text(json.dumps(pack,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (p/f'{DAY}.charts.md').write_text(render_reviewed_markdown(pack),encoding='utf-8')
    from .render.precharts_gallery import render_precharts_gallery
    render_precharts_gallery(DAY,plans_dir=p,blob_dir=out,out_path=root/'assets/precharts/index.html')
    return pack

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=ROOT)
    print(f'编辑复核图表：{run(ap.parse_args().root)["total"]}张')
