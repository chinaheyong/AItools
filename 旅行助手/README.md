# 旅行助手 Skill

先登记旅行资料，再生成适合同行人的图文行程。支持家庭、情侣、朋友与独行出游，提供可复用档案、旅行资料填写页、行程规划及 PDF / HTML 攻略。

[下载可导入 ZIP](travel-assistant.zip?raw=1) · [查看 SKILL.md](travel-assistant/SKILL.md) · [预览 PDF 样本](travel-assistant/assets/guide-example.pdf) · [SHA-256 校验](travel-assistant.sha256)

## 开始使用

1. 下载并解压 `travel-assistant.zip`，保留完整的 `travel-assistant` 文件夹；该文件夹内直接包含 `SKILL.md`。
2. 放入宿主的技能目录，或使用支持 ZIP 的技能导入功能。Codex 常用路径为 `~/.codex/skills/travel-assistant/`；Claude Code 常用路径为 `~/.claude/skills/travel-assistant/`。其他智能体请按自身的技能导入说明操作。
3. 新开对话，输入：

> 使用旅行助手，先打开详细资料卡，帮我登记旅行资料，保存后再问这次去哪里玩。

技能使用宿主提供的文件、终端、搜索或浏览能力，不依赖固定工具名。Antigravity、WorkBuddy 等宿主能否完整运行，取决于其技能、文件、终端和浏览支持；本次发布未逐一验证这些客户端。

## 主要功能

- 五步资料页：家庭成员、住宿与床宽、节奏饮食、交通偏好、核对保存；也接受口述登记。
- 区分长期偏好与本次旅行条件，核对人数、儿童身高、分房与每张床宽。
- 结合交通、酒店房型、餐饮、预约、天气和预算规划日程，标出待核实事项。
- 默认生成森林绿图文 PDF，并保留同源 HTML；附地点、导航和机票查询入口。
- 支持实景照片检索与署名、路线 SVG、航班入口和档案存储辅助脚本。
- 只辅助规划，不自动购票、订房或付款。

## 资料卡与预览

- `travel-assistant/assets/intake.html`：资料填写页。
- `travel-assistant/assets/guide-example.html`：图文版式样本，保留整个目录后可在本机打开。
- `travel-assistant/assets/guide-example.pdf`：随包 PDF 样本，内容明确标为虚构演示。

通过助手启动以下命令，页面才支持直接保存档案；从文件夹双击静态页面时使用复制文本方式回传：

```sh
python3 "<技能目录>/scripts/profile_store.py" start-intake --open
```

尖括号内容需要替换为实际路径。已有档案须先确认归属；教学演示或为别人登记时，助手应使用独立的 `TRAVEL_ASSISTANT_HOME` 目录。

## 运行条件

- 资料保存：Python 3.9 或以上。
- PDF 导出：Node.js 与本机 Google Chrome / Microsoft Edge / Chromium；可选 Playwright 增强检查。也可从 HTML 页面点击“存为 A4 PDF”。
- 实时资料核查：宿主提供的联网搜索或浏览能力；价格、库存、规则和预约状态仍需对应日期核实。

```sh
node "<技能目录>/scripts/render_pdf.mjs" --check
```

## 隐私与分享

默认档案位于 `~/.travel-assistant/profile.md`，不保存在 Skill 中。发布包仅含通用技能、空白模板、辅助脚本与明确标注的示例，不含真实用户档案、历史备份或实际旅行攻略。脚本在读取已有档案前要求确认归属。

资料保存在本机不代表模型推理离线；宿主读取的内容可能发送给所使用的模型服务。多人使用同一系统账号时，这一确认流程不能替代操作系统权限隔离。

随包示例照片的作者、来源及许可见 [图片来源](travel-assistant/assets/sample-images/SOURCES.md)。示例中的目的地、日期和金额不作为实时出行建议。

## 本次发布核验

打包日期：2026-12-02（Asia/Shanghai）。已检查 Skill 结构、脚本语法、样本本地资源、ZIP 完整性及压缩包与源码的逐文件一致性；未宣称所有智能体客户端均已实测。
