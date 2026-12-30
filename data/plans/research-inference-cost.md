# 国产替代观察 · 工作题《昇腾替代英伟达，先算一百万个输出 Token 的成本》

2026 年 12 月 31 日核算基准　｜　[选题池 #57](TOPIC_POOL.md)　｜　[看板](https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/#inference-cost)　｜　[计算器](https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/inference-cost.html)

## 选题会提要

用同一批长上下文请求比较采购方式。计入输入处理，每百万合格输出 Token 的自购情景为昇腾 2.45 元、英伟达 0.71 元。长租估算为 2.48 元对 1.04 元，按英伟达公开按需价付满全月则为 2.48 元对 3.86 元。价格条款可以改变选型。SM100 只确认架构，GB200 用于估价。线上并发和时延不同，离线同并发图只比较解码，缺同负载电表。
图一拆开输入与解码成本。图二固定业务量，切换自购、大宗合同与按需云价。优先追查实际机型、同一时间窗的电量和合格输出、可比合同。有新原件才评估成稿，无新增则留在看板。第 12 期起参与比较，未排期。

## 采购决策与报道范围

一家已有稳定调用量的企业在续签长期算力合同时，有时间比较自建集群和大额合同。临时扩容的企业面对的可能只有按需报价。用这两个假设场景开篇，分别交代锁定期、可交付规模和空闲时计费方式。不要虚构客户或把合同价写成人人可得。稿件建议 2,800—3,800 字，仅占用一个候选题。与课件 2.3 的采购案例、4.7 的产业链讨论互相参照。

## 可复算的基准

1. 先区分三类数。DeepSeek 的每卡时收入 17.6 与 47.5 美元之比约为 37.1%，受定价和业务组合影响。线上每卡解码吞吐之比为 7,409 ÷ 17,840，约 41.5%。未命中预填充吞吐之比为 26,030 ÷ 77,740，约 33.5%。三个比率不能替换。[1–3]
2. 线上表以“某竞品”标注对照侧，可与官方问答的收入口径交叉核对。SM100 对应多个产品。离线解码要求同一高速互联域内 64 卡，GB200 NVL72 符合条件。预填充基准只用 4 张英伟达卡。两阶段具体设备仍待采购清单或部署方确认。计算器可以切换 B200 与混合估价。[1–9]
3. 统一到每百万合格输出。按 12 月 1 日 16—18 时 V4.1 Flash 线上样本，以卡数配置和吞吐反推输入输出比 R≈124.5。缓存命中率 h=97.2%，因此需新处理 348.6 万输入。预填充卡时为 100万 × R × (1−h) ÷ (3,600 × 未命中吞吐 × 80%)。解码卡时为 100万 ÷ (3,600 × 输出吞吐)。各段乘相应有效卡时成本后相加。基准按合格率 100% 演示，若包含失败和重试，需再除以合格率。预填充工作负载 80% 与全年利用率 75% 分开。
4. 自购以八卡 650E 的 448 万元报价代理昇腾集群，英伟达按 HIVE 项目 1.65 亿美元 ÷ 2,304 × 8 × 6.6998 折合 383.84 万元。10 月公告一处写 2,303 卡，取 6 月与 11 月一致的 2,304 卡。按四年折旧，分摊网络、用电、机位、维保、人工及软件迁移，得到每有效卡时约 29.12 元和 22.68 元。实际部署、税费和合同范围须逐项替换。[10,12–14,18]
5. 租赁以昇腾八卡每月 12 万元报价对照。HIVE 的计算服务部分约 2.20 亿美元，剔除连接与存储，按 2,304 卡、3 年摊至每卡时约 3.63 美元。CoreWeave 四卡实例每小时 55.08 美元，折合 13.77 美元。计入客户自付运维、适配等项目，合同已含费用不重复。按需开停另算，不能用付满全月的结果代表短时扩容。两种海外价格均未证明可复现线上拓扑。[11–15]

## 图表与验证

**图一　同一批请求的成本分解**。用两根堆叠条区分预填充与解码。昇腾约 1.3543 + 1.0919 元，GB200 估价约 0.3531 + 0.3531 元。用未舍入数计算。旁注线上首字时延中位数为 277 和 205 毫秒，两侧并发不同。单列离线基准，固定 131,072 上下文、64 卡、每卡 64 路和相同推测解码设置，读图约为每卡每秒 8,380 和 18,000 个输出。禁止将离线解码和线上输入拼成同负载实测。[2–6]

**图二　采购条款改变成本排序**。三组并排条使用同一纵轴，用看板对应的三组参数复算。以同一业务量和自购基准反推，昇腾若要持平，八卡整机价上限约 74.62 万元。该上限随吞吐、利用率和迁移费改变。优先用具名客户账单替换估价。

## 采访清单和不成稿条件

- 向部署方核对两个阶段的设备型号、互联、卡数、版本、请求轨迹、缓存策略、并发、首字与尾部时延。以相同服务目标下的合格输出量重算。
- 向机房索要同一时间窗整机交流侧电量和合格输出数。14.5 kW 与整柜 120 kW 是规格或预算。基准推算约 0.168 和 0.057 kWh／百万输出。已含设施耗电的读数不再乘 PUE，未取得电表前不下实测能效结论。[16–17,19]
- 向客户取得同期、同配置、同服务边界的合同或账单，列明保底、空闲、网络与存储、迁移工时及良率损失。若在同服务目标和可比长约下昇腾成本更低，修订当前结论。若只有高价按需云对照占优，结论仅限该报价情景。
- 选题会须记录相对本基准新增的原件和日期。无增量则继续观察，不复述网站专题，不自动排期。

## 来源与读数边界

- [1] DeepSeek 部署问答，SM100 与每卡时收入 https://github.com/deepseek-ai/DeepInfer/blob/cdd32f0ce5827ccdb817745d961d27c5353ec61e/doc/inference_deployment_qa.md
- [2] DeepSeek 线上披露入口，2026 年 12 月 1 日 https://mp.weixin.qq.com/s/8Y1J1SYx3F6qTCtIlD3pWg
- [3] 上述线上表格的转载图，限原图字段，不能独立确认机型 https://cdn3.ldstatic.com/original/4X/1/6/b/16b18768105e4b26a5c0290c919a29434cbe2f42.jpeg
- [4] DeepInfer 固定版本 cdd32f0c，预填充与解码的配置差异 https://github.com/deepseek-ai/DeepInfer/blob/cdd32f0ce5827ccdb817745d961d27c5353ec61e/README.md#performance-benchmarks
- [5] DeepInfer 昇腾解码曲线 https://github.com/deepseek-ai/DeepInfer/blob/cdd32f0ce5827ccdb817745d961d27c5353ec61e/doc/images/decode_pareto_ascend.png
- [6] DeepInfer 英伟达解码曲线 https://github.com/deepseek-ai/DeepInfer/blob/cdd32f0ce5827ccdb817745d961d27c5353ec61e/doc/images/decode_pareto.png
- [7] NVIDIA 架构支持表，SM100 覆盖范围 https://docs.nvidia.com/bionemo/inference-runtime/references/support-matrix/
- [8] NVIDIA GB200 NVL72 互联规模 https://www.nvidia.com/en-us/data-center/gb200-nvl72/
- [9] NVIDIA DGX B200 单机规格 https://docs.nvidia.com/dgx/dgxb200-user-guide/introduction-to-dgxb200.html
- [10] Mysteel 12 月 29 日 650E 市场报价，非成交凭证 https://suanli.mysteel.com/a/26122909/3FE5E080F345D153.html
- [11] 昇腾八卡租赁页面，公开报价 https://www.861.cn/suanli/ascend-950dt-8card.html
- [12] HIVE 10 月 27 日公告，采购额、融资及服务范围，第 1 注 https://www.sec.gov/Archives/edgar/data/1720424/000106299326005585/exhibit99-1.htm
- [13] HIVE 6 月 18 日签约公告，计算合同额 https://www.hivedigitaltechnologies.com/news/hives-buzz-hpc-closes-usd-220-million-sovereign-ai-gpu-contract-with-bell-ai-fabric-for-cohere-inc/
- [14] HIVE 11 月 9 日业绩，卡数和合同期限 https://www.sec.gov/Archives/edgar/data/1720424/000106299326005856/exhibit99-1.htm
- [15] CoreWeave 四卡 GB200 实例按需价，动态页，12 月 31 日取样 https://www.coreweave.com/pricing
- [16] 华为 Atlas 650E 输入功率 https://www.hiascend.com/en-sg/hardware/ai-server?tag=650e
- [17] NVIDIA 整柜功率预算表 3 https://docs.nvidia.com/mission-control/docs/2.5.0/systems-administration-guide/prs/faq
- [18] 中国货币网 12 月 30 日汇率中间价检索 https://www.chinamoney.com.cn/chinese/ccprnoticecontent/index.html?searchDate=2026-12-30
- [19] MLCommons 数据中心推理测试和能耗口径入口 https://mlcommons.org/benchmarks/inference-datacenter/
