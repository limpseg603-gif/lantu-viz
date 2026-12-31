// 澜图 · 项目报告
// 与 docx 报告同源的结构化摘要，便于现场演示时直接在系统里翻。

import { useEffect, useState } from "react";
import { api, fmtNum } from "../lib/api.js";

const SECTIONS = [
  {
    id: "s1", title: "一、项目背景与目标",
    paras: [
      "国家水质自动综合监管平台按小时发布全国自动监测断面的实时数据，但平台本身只提供表格滚动展示，缺少跨维度的比较、地理分布与自动化分析能力。本项目以该平台为唯一数据源，构建「采集—清洗—可视化—智能分析」的闭环，目标是把分散的断面读数变成可判断的水质态势。",
      "设计上遵循三条原则：数据可溯源（每条记录保留原始快照与原始精度）、图表有口径（限值判定严格按 GB 3838-2002 与《地表水环境质量评价办法》）、结论可证伪（每张图都能定位到它回答的问题）。",
    ],
  },
  {
    id: "s2", title: "二、数据采集与预处理",
    paras: [
      "平台前端通过 POST /GJZ/Ajax/Publish.ashx 的分页接口取数，单页最多约 100 条。采集器按 PageIndex 逐页拉取，以（省份、流域、断面、监测时间）四元组去重，避免翻页期间数据滚动造成重复。",
      "平台把数值包在 span title 为「原始值：X」的标签中，外层显示值已做四舍五入。采集器优先解析原始值，例如电导率显示 428.4 而原始值为 428.37。这一处理使后续统计不被展示精度截断。",
      "缺失值以两个短横标识，统一转为空值而非 0；水质类别以 1~6 编码，另有 -1 表示缺测。监测时间只有「月-日 时:分」，按采集时刻补全年份，并对跨年情况做回溯判断。",
    ],
  },
  {
    id: "s3", title: "三、可视化设计",
    paras: [
      "全国时只有一个真实口径：水质类别。六级色带（青碧到朱砂）因此成为全系统唯一的数据色，界面本身保持中性，彩色只出现在数据上。",
      "静态图形 13 种，覆盖构成、对比、分布、相关、地理五个分析维度；动态图形 8 种，用交互完成下钻、筛选与逐层展开；Flint 负责把自然语言直接翻译成图表规格。",
    ],
  },
  {
    id: "s4", title: "四、智能体设计",
    paras: [
      "智能体采用「意图解析 → 计划生成 → 技能注册表 → 编排执行 → 结果校验」的分层结构。能力以技能为单位登记，每个技能声明输入、输出、超时与是否需要人工审批。",
      "执行过程以事件流逐步推送到前端，用户可以看见每一步在做什么，而不是只等一个最终答案。涉及写入数据或触发外部动作的技能，会在执行前停下来请求确认。",
    ],
  },
];

export default function ReportView() {
  const [kpi, setKpi] = useState(null);

  useEffect(() => {
    api.overview().then((d) => setKpi(d.kpi)).catch(() => {});
  }, []);

  return (
    <div className="report">
      <nav className="report-toc" aria-label="报告目录">
        <div style={{ fontSize: 11, color: "var(--ink-mute)", padding: "0 8px 8px" }}>目录</div>
        {SECTIONS.map((s) => (
          <a className="toc-item" key={s.id} href={`#${s.id}`}>{s.title}</a>
        ))}
      </nav>

      <article className="report-body">
        <div style={{ display: "flex", gap: 26, paddingBottom: 18, borderBottom: "1px solid var(--line)", marginBottom: 22 }}>
          {[
            ["断面", kpi ? fmtNum(kpi.stations) : "—"],
            ["省级行政区", kpi ? kpi.provinces : "—"],
            ["流域", kpi ? kpi.basins : "—"],
            ["累计快照", kpi ? kpi.snapshots : "—"],
          ].map(([k, v]) => (
            <div key={k}>
              <div style={{ fontSize: 11, color: "var(--ink-mute)" }}>{k}</div>
              <div className="num" style={{ fontSize: 20, fontWeight: 600 }}>{v}</div>
            </div>
          ))}
        </div>

        {SECTIONS.map((s) => (
          <section id={s.id} key={s.id}>
            <h2>{s.title}</h2>
            {s.paras.map((p, i) => <p key={i}>{p}</p>)}
          </section>
        ))}

        <h2>五、结论</h2>
        <p>
          全国水质以Ⅱ类为主，优良水体占比九成以上；污染断面高度集中于海河、淮河等平原流域，
          首要超标因子是总磷。平台综合类别按月评价周期判定，而本项目展示的是断面瞬时实测值，
          两者之间存在约 4% 的口径差，这一差异本身也说明：实时监测适合发现异常，正式评价仍需完整周期数据。
        </p>
      </article>
    </div>
  );
}
