# 售后工单智能判定系统 - 后端

基于 FastAPI + MySQL + DeepSeek（火山方舟）的售后工单判定与 AI 辅助回复后端。

## 功能
- 工单全生命周期（新建/详情/筛选/删除）
- 规则引擎 R001–R006、证据拦截、规则启停与结论可配置
- DeepSeek 判定：分类、建议、置信度、依据、话术
- 规则与 AI 一致性校验
- Agent 工具查询 + 调用日志
- 知识库/快捷回复、轻量 RAG、AI 自动回复草稿
- 会话消息落库、审计日志（含操作人）
- 统计接口、105 条评测集与抽样准确率

## 技术栈
FastAPI、pymysql、OpenAI SDK（兼容火山方舟）、Docker MySQL 8.0

## 启动
1. 复制 `.env.example` 为 `.env`，填写 `ARK_API_KEY`
2. 启动数据库：`docker compose up -d`
3. 创建虚拟环境并安装：`pip install -r requirements.txt`
4. 启动：`uvicorn app.main:app --reload --port 8000`
5. 接口文档：`http://127.0.0.1:8000/docs`

## 数据库
MySQL 8.0，端口 3307，库名 `after_sales`，密码 `123456`（仅本地开发）。
首次启动由 `init-sql/` 自动初始化；新增表（知识库、消息、审计、评测、用户）需手动执行仓库内 SQL 或按说明补建。

## 账号
- agent / 123456
- admin / 123456

## 评测
`GET /eval?limit=10` 抽样返回分类准确率。