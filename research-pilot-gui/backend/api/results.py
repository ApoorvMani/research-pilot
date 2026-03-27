"""results.py — REST endpoints for browsing saved agent results."""
from fastapi import APIRouter, HTTPException
from tools.results import list_results, load_result

router = APIRouter()

SUMMARY_KEYS = {
    "scouts":      ["id", "domain", "topics", "timestamp", "paper_count", "gap_count"],
    "searches":    ["id", "query", "timestamp", "paper_count"],
    "experiments": ["id", "task", "timestamp", "success", "metrics"],
    "analyses":    ["filename", "timestamp", "model", "problem"],
    "plans":       ["id", "scout_id", "idea_index", "idea_title", "timestamp"],
}

def _summarise(category: str, items: list[dict]) -> list[dict]:
    keys = SUMMARY_KEYS.get(category, [])
    return [{k: item.get(k) for k in keys} for item in items]

@router.get("/results/scouts")
async def get_scouts():
    return _summarise("scouts", list_results("scouts"))

@router.get("/results/scouts/{result_id}")
async def get_scout(result_id: str):
    r = load_result("scouts", result_id)
    if not r: raise HTTPException(404, "Scout result not found")
    return r

@router.get("/results/searches")
async def get_searches():
    return _summarise("searches", list_results("searches"))

@router.get("/results/searches/{result_id}")
async def get_search(result_id: str):
    r = load_result("searches", result_id)
    if not r: raise HTTPException(404, "Search result not found")
    return r

@router.get("/results/experiments")
async def get_experiments():
    return _summarise("experiments", list_results("experiments"))

@router.get("/results/experiments/{result_id}")
async def get_experiment(result_id: str):
    r = load_result("experiments", result_id)
    if not r: raise HTTPException(404, "Experiment result not found")
    return r

@router.get("/results/analyses")
async def get_analyses():
    return _summarise("analyses", list_results("analyses"))

@router.get("/results/analyses/{stem}")
async def get_analysis(stem: str):
    r = load_result("analyses", stem)
    if not r: raise HTTPException(404, "Analysis result not found")
    return r

@router.get("/results/plans")
async def get_plans():
    return _summarise("plans", list_results("plans"))

@router.get("/results/plans/{result_id}")
async def get_plan(result_id: str):
    r = load_result("plans", result_id)
    if not r: raise HTTPException(404, "Plan result not found")
    return r
