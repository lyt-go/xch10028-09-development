# 考古发掘资料管理系统

考古学家、发掘技师和文物修复师共同管理考古发掘探方，记录出土遗物遗存，鉴定修复后按发掘规程编制报告归档。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 遗址登记 | `site_register` | 遗址档案 | 遗址编号、遗址名称、所属年代 |
| 探方布设 | `trench_layout` | 探方档案 | 探方编号、所属遗址、边长尺寸 |
| 地层记录 | `stratum_record` | 地层档案 | 所属探方、层位编号、土层描述 |
| 遗物登记 | `artifact_register` | 遗物档案 | 遗物编号、出土地点、出土层位 |
| 遗迹记录 | `feature_record` | 遗迹档案 | 遗迹编号、所属探方、遗迹类型 |
| 摄影记录 | `photography_log` | 照片档案 | 拍摄对象、拍摄类型、拍摄角度 |
| 绘图档案 | `drawing_archive` | 绘图记录 | 绘图编号、绘图对象、绘图类型 |
| 土样采集 | `soil_sample_tag` | 土样档案 | 样品编号、取样探方、取样层位 |
| 测年鉴定 | `dating_test` | 测年记录 | 送检样品、测年方法、测年结果 |
| 文物修复 | `restoration_record` | 修复档案 | 修复对象、病害类型、修复方法 |
| 保存环境 | `conservation_env` | 环境记录 | 保存空间、温度读数、湿度读数 |
| 陶器类型学 | `ceramic_typology` | 类型记录 | 器物编号、器型类型、纹饰描述 |
| 发掘日志 | `daily_journal` | 日志档案 | 发掘日期、所属探方、工作内容 |
| 测绘记录 | `survey_mapping` | 测绘数据 | 测绘对象、测绘方法、控制点数量 |
| 田野报告 | `field_report` | 报告档案 | 报告编号、所属遗址、报告章节 |
| 学术论文 | `academic_paper` | 论文档案 | 论文标题、研究遗址、作者团队 |
| 合作团队 | `cooperation_team` | 团队档案 | 团队名称、所属机构、参与人员 |
| 公众传播 | `public_outreach` | 传播资料 | 资料名称、传播主题、目标受众 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 比例错图撤回流转（FEAT-1740 / DRAW-1740）

归档图比例标错后，系统新增「比例错图撤回单」流转，把**错标原图**、
**经实测凭证认定的 1:20 更正版**与**遗迹编审号**接成一条可追溯链路。
场景锚点数据在 `backend/app/scenario_feat1740.py`（首次建库时写入）：

| 编号 | 含义 |
| --- | --- |
| `FEAT-1740` | 原遗迹编审号（同时是青岗遗址 F1740 房址遗迹编号），重开编审卷的入口 |
| `DRAW-1740`（id=19） | 原图，图签错标 `1:10`，旧图纸交件号 `JJ-1740-01`，已归档封存 |
| `DRAW-1740`（id=21） | 测绘员补报的 `1:20` 更正版，交件号 `JJ-1740-01-R1`，另存勘误依据 `PZ-1740-01` |
| `DRAW-1740`（id=20） | 另一遗迹 `FEAT-1741`（北坡遗址）的**同编号同类图**，`1:20` 且与自有凭证 `PZ-1741-02` 闭合，不得被更正版替换 |
| `CW-1740` | 比例错图撤回单，由编审员录入第一条意见时自动生成（`drawing_withdrawal` 模块） |

核心规则（实现于 `backend/app/services/review_desk.py`）：

1. **首条意见触发撤回**：`POST /api/review-desk/review/FEAT-1740/opinions`
   录入第一条意见即生成 `CW-1740`，撤回单同时挂上原图快照与更正版，并回填两边的撤回标记。
2. **凭证认定归属、拒绝重号错换**：`POST /api/review-desk/identity/verify`
   用实测凭证的控制点/尺寸链比对候选图纸；候选 id=21 命中，候选 id=20（FEAT-1741 重号图）被排除。
3. **原图禁止新审定、意见不静默替换**：
   `POST /api/review-desk/review/FEAT-1740/dimension-check` 传 `图纸id=19` 办尺寸审定返回
   `ok:false / code=ORIGINAL_WITHDRAWN`；既有意见逐条保留并给出`证据效力`与处置建议
   （错标图上的原始量测仍可作校对证据，按 1:10 的换算结论须用更正图重办）。
4. **尺寸核对接口必须关联撤回单**：撤回单不存在时返回 `WITHDRAWAL_REQUIRED`；
   在更正版 id=21 上办 `比例核验` 会校验图上尺寸×比例与实测米数闭合（8.40/7.20/0.60m）；
   `动作=尺寸审定` 只**新增**一条依更正版的审定意见，不改写旧意见。
5. **资料校对分流**：`POST /api/review-desk/review/FEAT-1740/proofreading`
   返回「可部分校对」清单（编号链、著录、探方、摄影、凭证等 6 项）与
   「须用更正图重办」清单（尺寸换算、比例核验、尺寸审定、目录著录等 5 项）。
6. **原编审号重开**：`GET /api/review-desk/review/FEAT-1740` 一次返回编审单、撤回单、
   原图/更正版/重号图、凭证、带证据评估的意见列表、下一步比例核验用图与校对计划。
7. **旧交件号回溯**：`GET /api/review-desk/handover/JJ-1740-01` 返回撤回单内封存的
   当时原件快照（比例仍是 1:10）与该交件号下录过的意见；
   `JJ-1740-01-R1` 返回更正版与勘误依据；`JJ-1741-02` 仍独立可开。
8. **撤回单办结**：`POST /api/review-desk/withdrawals/CW-1740/actions`
   `{"action":"办结撤回"}` 后原图封存、更正版成为唯一比例核验依据。
   撤回单也走通用资源契约：`GET /api/drawing_withdrawal`、
   `POST /api/drawing_withdrawal/{id}/actions`（动作 `核验凭证`/`办结撤回`/`驳回更正`）。

前端入口：侧边栏「错图撤回编审台」→ `/review-desk`（`frontend/src/views/ReviewDeskView.vue`），
台账页 `/drawing_withdrawal`、`/editorial_review` 复用共享工作台。

端到端验收脚本（标准库，无需额外依赖）：

```bash
cd backend
./run.sh            # 另开终端启动后端（首次会建库并写入 FEAT-1740 场景）
.venv/bin/python scripts/verify_feat1740.py
```

脚本按上述验收顺序驱动真实 HTTP 接口，约 55 项断言全部通过即流转完整。
