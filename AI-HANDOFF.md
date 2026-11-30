# 排放监测与离线化验 · AI 交接

仓库 `lanxinova/emission-monitoring`，默认分支 `master`，本指南核对的源码提交 `7c4329e908fed274e8911149e0e4176e7a03022f`。

## 接手顺序

读取 [AGENTS.md](AGENTS.md)、[README.md](README.md) 和主仓 [AI 导入指南](https://github.com/lanxinova/smart-power-plant/blob/main/AI-IMPORT.md)。开发前对照中央任务台账、目标分支和 Git 状态。复现时按需检出本页固定提交。

## 业务链路

配置排放测点和标准 → 登记监测读数并查看告警和报表。独立化验台账保存脱硫、废水样品身份与指标。

## 源码入口

- [backend/app/api/readings.py](backend/app/api/readings.py)
- [backend/app/api/standards.py](backend/app/api/standards.py)
- [backend/app/api/lab.py](backend/app/api/lab.py)
- [backend/app/models/lab.py](backend/app/models/lab.py)
- [frontend/src/pages/ChemistryLab.tsx](frontend/src/pages/ChemistryLab.tsx)

## 改动时优先核查

- 样品身份跨指标固定；同样品同指标唯一。核查类别、单位、时间、有限值、角色和历史迁移。
- 烟气读数路径与人工化验台账分别追查，使用虚构指标演示。

## 局部回归

按仓内 README 和 [CI 配置](.github/workflows/quality.yml) 安装依赖。建议先在新终端复跑任务相关用例，再按 CI 扩大验证范围。

```bash
cd backend
python -m pytest -q tests/test_lab.py tests/test_application.py
```

界面改动在 `frontend/` 运行 `npm ci && npm run build`。交接时保存实际 SHA、复跑结果与未覆盖边界。演示和验证使用虚构数据。
