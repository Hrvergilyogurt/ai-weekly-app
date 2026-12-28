# 工作题《云厂商要核验哪些客户》

公司观察，2,200 至 2,800 字。与第 13、14 题的芯片出口与海外租赁分开。　｜　课程 2.5、2.6、2.11、6.8、8.5。　｜　2026-12-29 研究储备，未排期

## 选题会提要

云厂商怎样查明谁在买算力、谁在调用模型、用户内容又交给了谁。以中美蒸馏争议、美国对算力远程访问的规定和美国企业本地使用中国模型的披露比较合同、合规和迁移成本。 规则与争议可先核查。量化误拒率、交付损失须有真实客户条款、可比较申请总量与申诉记录。不得将国会建议或企业指控写成生效禁令或违法裁定。

## 报道结构

分开三种依据。微软对前沿规模算力和高风险模型能力访问的倡议、云厂商产品条款、现行出口管制对特定交易的要求。分别核对法域、客户和适用的服务。不能将它们合写成面向所有 API 用户的新规定。

## 图解

图一　同类客户从申请、补件、核验、获得权限到申诉恢复的时长。给出申请总数和误拒认定方法。分别看新增审核成本、客户流失及违规事件，避免仅凭拦截量评估安全成效。

## 采访清单与反证

核对两家云服务商同类产品条款或带日期的变更通知，以及一方企业采购记录。如新增核验只涉及极少数高风险账户、其他客户开户时间未变，缩小标题和结论范围。

### 中美模型交易的四组证据

|业务环节|已核材料|还需取得的证据|
|---|---|---|
|训练输出|Anthropic 2月披露约2.4万个账号和逾1,600万次交互。9月另称部分用户请求被转发。中国商务部9月9日反对美方指控。9月10日《华尔街日报》报道月之暗面谢绝评论、DeepSeek 未回应。|对应版本合同、样本用途、审计记录及独立对照。账号、交互和训练样本不能互换，未回应不代表承认。|
|训练环境|路透查阅300余份文件。heise 引述的上游 ChinaTalk 调查后补记 Invisible 的否认。|训练环境授权、评分规则与数据使用许可。不能将文件数当涉事企业数，也不能由所售模拟任务推断客户资料已泄露。|
|中国模型在美国部署|Airbnb 与 DoorDash 向国会表示在美国运行模型且未直接向中国开发者付款。后者多数用途几乎能立即替换，一项深度集成应用可能长达六个月。|权重许可、托管合同、日志外发与替换试验。模型采用、开发商收入、跨境传输各需独立证据。|
|特定算力访问|11月19日生效的美国规则涉及特定物项的出口、再出口和境内转移。核对已知用途、总部或最终母公司总部、单一或相连中心合计超过1,200万聚合TPP、存量过渡与例外。|许可状态、可替代容量、实际延期账单和客户争议。不得把所有租用算力视为停供。|

图二　标出开发者、托管商、训练环境供应商和使用者之间的资金、数据与许可流向。分别对接 #13 的交易范围、#14 的实际交付和 #16 的权重分发。保留原有排期，仅共用核查材料。

## 截稿核验

规则与争议可先核查。量化误拒率、交付损失须有真实客户条款、可比较申请总量与申诉记录。不得将国会建议或企业指控写成生效禁令或违法裁定。 引用法案时保留国会届次与文本版本。取得新文本后再改动状态，涉及换届则另记编号和差异。

## 资料与原件

- [1] 微软倡议第 3 项　https://blogs.microsoft.com/blog/2026/12/08/ai-safety-cant-wait/
- [2] 白宫协调执法备忘录　https://www.whitehouse.gov/wp-content/uploads/2026/12/SI_Force_Protecting_America.pdf
- [3] BIS 暂行最终规则 §744.24　https://www.govinfo.gov/content/pkg/FR-2026-11-19/html/2026-23529.htm
- [4] Anthropic 2月披露　https://www.anthropic.com/news/detecting-and-preventing-distillation-attacks
- [5] Anthropic 9月报告　https://www.anthropic.com/threat-intelligence-report-september-2026
- [6] 美国三机构联合公告说明　https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4592113/nsa-and-others-warn-china-based-ai-companies-are-distilling-us-frontier-ai-mode/
- [7] 中国商务部回应　https://www.mofcom.gov.cn/xwfb/xwfyrth/art/2026/art_1439afbf24d941bfaefba078aacf340c.html
- [8] 华尔街日报 9月10日企业回应　https://www.wsj.com/tech/ai/chinese-ai-giants-accused-of-sending-millions-of-user-queries-to-u-s-models-768c9d26
- [9] 路透 11月17日文件调查　https://bdnews24.com/technology/1cvvjvxd8c
- [10] heise 训练数据报道　https://www.heise.de/en/news/US-firms-reportedly-sell-AI-training-data-to-China-11522464.html
- [11] ChinaTalk 调查及企业否认　https://www.chinatalk.media/p/the-us-is-selling-rl-environments
- [12] 美国众议院两委员会调查报告　https://homeland.house.gov/wp-content/uploads/2026/11/2026.11.20-Joint-Report-PRC-AI-Models.pdf
- [13] 华尔街日报 11月26日评论　https://www.wsj.com/tech/a-game-changing-move-just-gave-america-the-edge-over-china-in-ai-53492e2c
- [14] 白宫 NSTM-4　https://www.whitehouse.gov/wp-content/uploads/2026/04/NSTM-4.pdf
