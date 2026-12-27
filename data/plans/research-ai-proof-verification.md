# 工作题《AI解开了数学难题，谁来验证答案》

技术解读 · 1,600—2,000 字　｜　课程 1.4、1.5、3.5、5.6　｜　供讨论，未排期

## 选题会提要

用纳维–斯托克斯方程案例拆解命题、推导、贡献归属与学界认可。分别核查有外力和无外力的结果，讨论企业采购科研智能体时如何验收。

## 报道结构

1. 用一行条件差异让读者读懂两份结论。
2. 逐项核对论文陈述、Lean工程版本、依赖、构建日志与独立复核。形式化检查不裁定授权。
3. 把验收条件写入采购清单。成本例子区分约1,300亿输出Token与所有尝试约3,000亿，不能相加。

## 已知与待证

OpenAI在9月披露的是有外力情形。11月陶哲轩介绍了另一个团队的无外力结果。关于优先权的争议、私人输入的使用与推导是否正确分别取证。不得将当事方自查写成独立裁决。

向专业数学研究者和独立形式化复核者分别核对题目与推导。没有可复跑记录时仅转述作者说明。奖项以克雷数学研究所公告为准。

## 图解

图一　区分四项证据。Lean负责形式推导检查，不能确认原题翻译、优先权或授奖。

![区分四项证据。Lean负责形式推导检查，不能确认原题翻译、优先权或授奖。](../../reference/editorial_briefs/figures/proof-checks.svg)

## 核查资料

- [1] OpenAI　论文、用量与 9 月 10 日调查更新 https://openai.com/index/navier-stokes-solution/
- [2] 陶哲轩　无外力情形的研究进展，11 月 20 日 https://terrytao.wordpress.com/2026/11/20/unforced-euler-singularity-unforced-navier-stokes-singularity-and-the-generalized-riemann-hypothesis/comment-page-1/
- [3] Alpöge、Buckmaster　论文与形式证明仓库 https://github.com/tristanbuckmaster/navier-stokes
- [4] 克雷数学研究所　千禧年难题更新，12 月 23 日 https://www.claymath.org/news/millennium-prize-problems-update-2/
- [5] 预印本　自然语言与 Lean 形式证明的对应关系 https://arxiv.org/html/2610.08144v1
- [6] FT　OpenAI 数学成果归属争议，9 月 9 日 https://www.ft.com/content/4d6d28a0-4b12-438e-8850-4b3d49fc57f5
