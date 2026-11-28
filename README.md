# 港区冷藏箱插座超温复核

断接环境下优先复核电柜与门封证据，复核与现场保温动作分别留底。 工作台面向码头冷箱巡检员，处理插座复核单和派发带测温巡线。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18201`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m reeferscan.cli evidence
docker compose exec -T app python -m reeferscan.cli compare --capacity 0
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
