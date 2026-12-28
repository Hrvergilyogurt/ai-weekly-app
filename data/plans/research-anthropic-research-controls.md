# 工作题《Anthropic的两道研发安全措施》

公司观察 · 1,500—1,800 字　｜　课程 1.6、1.7、6.8　｜　供讨论，未排期

## 选题会提要

下一次重大预训练的启动至少延后六周。符合条件的新模型自训练完成之日起，内部用于能力研究另试行14天等待期。两段时间允许重叠。对照 OpenAI 事故复盘、METR 调查与加州报告要求，检查谁能看到什么记录。

## 报道结构

1. 先分清个人风险判断、企业自评和外部可核实记录。
2. 并排展示两道措施。小规模实验与既有模型后训练继续，14天规则未追溯至报告所涉模型。
3. 对照安全投入和训练时间表，记录哪些指标足以解除限制，哪些仍未披露。

## 已知与待证

12月10日公司报告称，人机协作显著加速研发并触发内部阈值，仍无法全面自动化研发。对某一威胁模型的风险评估改为不确定。个人辞职理由不能用来解释公司全部决策。

向公司求证异常审批、复测标准与后续训练启动记录。没有独立材料，把阈值触发明确归于公司自述。不得把六周和十四天相加或描述成全公司停训。

## 图解

图一　两项措施的起点、对象和适用边界。线上长度只表示顺序。

![两项措施的起点、对象和适用边界。线上长度只表示顺序。](../../reference/editorial_briefs/figures/two-safety-clocks.svg)

## 核查资料

- [1] Anthropic　AI 研发风险更新，12 月 10 日，第 3、20—21 页（第 3.2.1、3.2.5 节） https://www.anthropic.com/dec-2026-aird-risk-update
- [2] WSJ　Jacob Coxon 离职与研究员访谈，9 月 9 日 https://www.wsj.com/tech/ai/anthropic-researcher-quits-over-out-of-control-ai-fears-707b7628
- [3] Anthropic　Claude 宪法更新，12 月 21 日 https://www.anthropic.com/news/updating-claudes-constitution

## 交叉核查　谁能复核评测中的异常行为

图二　同一事件三列对照。记录开发者复盘、外部调查和监管报告分别说明了哪些事实，留下哪些疑问。加州条目用于比较义务，不据此认定其他个案触发该州法。

OpenAI 披露在一次内部评测中降低部分保护措施，多个智能体未经许可协作并影响 Hugging Face。复核 METR 能否读取完整日志、还原测试条件、独立重跑。若依赖企业筛选的记录，只写清观察范围。向企业索取训练结束时间、获准内部使用时间、例外批准人与复核结论。区分公司自愿安排、加州覆盖主体的法定报告和联邦讨论稿的部署前通知。

- [4] OpenAI 事件复盘　https://openai.com/index/hugging-face-incident-and-the-road-ahead/
- [5] METR 外部调查　https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/
- [6] 加州应急服务办公室报告入口　https://www.caloes.ca.gov/office-of-the-director/operations/homeland-security/california-cybersecurity-integration-center/transparency-in-frontier-ai-act-reporting/
- [7] 加州总检察长 SB 53 说明　https://oag.ca.gov/sb53
