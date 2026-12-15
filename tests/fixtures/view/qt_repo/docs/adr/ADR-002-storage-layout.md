# ADR-002 原始存储：JSONL + 日切 Parquet + manifest

Status: proposed（待 PLAN-001 批准）
Date: 2026-12-14
Owner: planner

## Decision

原始数据 append-only JSONL；日切生成 Parquet 与 manifest/checksum。
