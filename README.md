# 青槐织带校样台

青槐社区织带教室的讲师录入练习纹稿，助教从冻结初样开稿并摆样，复核员逐格核准。学员凭领样号查阅固定的摆样和针法出处。

## 本地运行

需要 Python 3.11 标准库。在项目目录运行 `python3 -B -m web.server --db classroom.sqlite3`，在浏览器打开 `http://127.0.0.1:8000/`。可用 `--port` 改本地端口。重复启动使用原数据库，保留纹稿、稿版、核准和领样。示例需在网页显式录入。

## 一次完整办理

1. 讲师将 `samples/four-colors.json` 内的 `palette` 和 `rows` 内容分别录入色卡与布片表单。色卡为逗号分隔的色号。布片每行六项，依次为原号、色号、方向、原稿标记、原稿行号和针法批注，各项用 Tab 分隔。方向填 `L` 或 `R`，原稿行号用正整数。四色样例的 A、B、C、D 对应原稿行 14、11、13、12。
2. 导入成功后凭返回的纹稿号开稿。台位以提交次序从 1 连续编号。多次开稿各自演进。
3. 从现稿翻第 1–2 格，得到 B←、A←、C→、D→。闭区间内倒序并反转各片箭头，单格翻段只反转朝向。
4. 从新版给第 1 格补红。当前第 1 格是 B，红色与 B 一起留在现稿。每次成功编辑都会推进稿版。
5. 查看校样并逐格核准。当前稿版只有一份普通校样。相同校样同一格重复办理时保留首次核准号。另一个窗口改稿后，旧普通校样表单返回当前校样和 409，即使所选格实况相同。
6. 选一格暂时留空并尝试签出，网页会指出欠核台位。核齐后再签出，领样上记录各格实况、该布片的原稿行及针法批注、所用校样及核准号。
7. 之后可以继续编辑普通工作稿。服务重开后，在领样查询页用旧领样号查回原单。

## 公开表单

| 方法和路径 | 表单字段 | 成功响应 |
| --- | --- | --- |
| `GET /` | | 纹稿录入和开稿入口 |
| `POST /patterns` | `palette`, `rows` | 201，冻结号与初样 |
| `POST /drafts` | `release_id` | 201，独立稿号与初版 |
| `GET /drafts/{id}` | | 200，现稿 |
| `POST /drafts/{id}/turn` | `version`, `first`, `last` | 200，新版布局 |
| `POST /drafts/{id}/color` | `version`, `slot`, `color` | 200，新版布局 |
| `POST /drafts/{id}/correction` | `version` | 201，独立勘误样带 |
| `POST /drafts/{id}/undo-turn` | `version` | 200，撤销第一翻后的新版布局 |
| `GET /drafts/{id}/proof` | | 200，现版校样 |
| `POST /drafts/{id}/approve` | `sheet_id`, `slot` | 200，核准与欠核台位 |
| `POST /drafts/{id}/sign` | `sheet_id` | 201，固定领样 |
| `GET /tickets/{id}` 或 `GET /tickets?ticket_id={id}` | | 200，原号领样 |

POST 接收 `application/x-www-form-urlencoded`。无效录入、台位或色号返回 422，无业务写入。纹稿录入 422 回填色卡和原始行。未知纹稿、工作稿或领样号返回 404。旧稿版编辑返回 409 和现稿。旧校样核准、旧或他稿校样签出返回 409 和当前校样。签出欠核时返回 409 和欠核台位。成功签出保存当时的快照和引用，后续可继续办理普通工作稿。

Python 业务入口分别为 `pattern.imports.load_pattern`、`draft.opening.open_working_strip`、`draft.turns.submit_turn`、`draft.coloring.submit_color`、`proof.sheets.get_or_create_current_sheet`、`proof.approvals.approve_slot`、`issue.register.sign_sample` 和 `issue.lookup.read_signed_sample`。调用时先用 `web.storage.initialize_database` 初始化库，再使用 `web.storage.request_transaction` 提供的连接。会写入的业务操作应在写事务中调用。`proof.sheets.project_current_sheet` 可只读生成当前校样视图。

## 回归和演示

完整正常回归运行 `python3 -B check_project.py`。控制台物化项目时提供这个入口。完整套件使用临时数据库和回环 HTTP 服务，验证不按原稿行排序的初样、无效导入回填、独立开稿、翻段与补色、整版校样、拒签、固定领样和重开。断言失败返回非零。

运行 `python3 -B -m unittest tests.test_issues.IssueFlowTest.test_original_ticket_after_restart` 可演示从实际导入到签领和重开查询。演示打印 `POINTWISE_SCENARIO`，其中包含手算预期、实测布局、签出和查回所用的布片与核准出处。
