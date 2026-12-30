工作题《昇腾替代英伟达，先算一百万个输出 Token 的成本》

用同一批长上下文请求比较采购方式。计入输入处理，每百万合格输出 Token 的自购情景为昇腾 2.45 元、英伟达 0.71 元。长租估算为 2.48 元对 1.04 元，按英伟达公开按需价付满全月则为 2.48 元对 3.86 元。价格条款可以改变选型。SM100 只确认架构，GB200 用于估价。线上并发和时延不同，离线同并发图只比较解码，缺同负载电表。
图一拆开输入与解码成本。图二固定业务量，切换自购、大宗合同与按需云价。优先追查实际机型、同一时间窗的电量和合格输出、可比合同。有新原件才评估成稿，无新增则留在看板。第 12 期起参与比较，未排期。

[完整策划](../../data/plans/research-inference-cost.md) · [看板](https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/#inference-cost) · [逐项复算](https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/inference-cost.html)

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
