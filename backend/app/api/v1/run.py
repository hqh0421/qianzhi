"""运行记录 API：查看历史运行记录。"""

from fastapi import APIRouter

router = APIRouter()

# 运行记录内存存储（后续迁移到数据库）
_run_records: list[dict] = []


@router.get("")
async def list_runs(limit: int = 20):
    """获取最近的运行记录。"""
    return {"runs": _run_records[:limit]}


@router.get("/{run_id}")
async def get_run(run_id: str):
    """获取单条运行记录。"""
    for record in _run_records:
        if record.get("id") == run_id:
            return record
    return {"error": f"运行记录 {run_id} 不存在"}
