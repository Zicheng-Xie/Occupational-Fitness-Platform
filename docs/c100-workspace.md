# C100 工作台联调

接入版本为 [GitHub d7d8a7c](https://github.com/Zicheng-Xie/Occupational-Fitness-Platform/tree/d7d8a7c)。在线入口复用本地 FastAPI、表单、规则分流、Chroma 检索与报告。研究版的离线图导航、大小模型切换和批量评分未移植。C100 审计和比较协议面向单病种、双病种。请按病例选择模块。

## Windows 启动

在项目根目录执行。Ollama 已运行时跳过第一条，否则在独立终端启动它。

```powershell
ollama serve
# Run in another terminal
ollama pull qwen3.6:27b-q8_0
ollama pull nomic-embed-text
.\.venv\Scripts\python.exe -m uvicorn occupational_fitness_rag.api:app --host 127.0.0.1 --port 8017
```

打开 http://127.0.0.1:8017/ 。模型配置见 configs/workflow.yaml，本机生成使用 qwen3.6:27b-q8_0，向量使用 nomic-embed-text。

## 输入和结果

病例清单位于 data/cases/aftd_guideline_100_20261226/input_inventory.json。取其中的 input 文件正文、case_id 和 modules 即可。reference 目录仅用于离线评测。

```powershell
$base = 'http://127.0.0.1:8017'
$case = Get-Content data/cases/aftd_guideline_100_20261226/input_inventory.json -Raw | ConvertFrom-Json | Where-Object case_id -eq 'CASE-AF7395F5'
$body = @{case_id=$case.case_id; modules=$case.modules; text=Get-Content $case.input -Raw -Encoding utf8} | ConvertTo-Json
$job = Invoke-RestMethod "$base/assessments/text" -Method Post -ContentType 'application/json; charset=utf-8' -Body $body
Invoke-RestMethod "$base/assessments/jobs/$($job.job_id)"
```

重复最后一行查看进度。任务完成后检查 model_judgment_status 和 report_url。completed 表示任务结束，仍需单独确认模型状态。

- direct_red_flag 表示规则直接绑定指南，跳过生成。
- audit_exit 表示病例原句和指南条款通过审计后直接返回。complex_pq 表示进入两份候选判断的比较和引用校验。
- outputs/runs 下按病例和运行编号保存 rag_input.json、evidence_pack.json、llm_judgment_audit.json、llm_judgment.json 和报告。模型失败时可能没有 llm_judgment.json。
- 审计记录中的 fitness 是研究分类。proposed_outcome 保留原始建议。必填事实未核实时工作台会显示 insufficient_information。规则结论独立保留，所有结果均需人工复核。
