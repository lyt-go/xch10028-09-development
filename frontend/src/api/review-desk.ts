/** FEAT-1740 遗迹编审 × 比例错图撤回流转接口封装。 */
import { request } from './client'

export type DeskResult = Record<string, any>

async function send<T = DeskResult>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const body = await response.json()
      detail = body?.detail || body?.message || detail
    } catch {
      /* 非 JSON 错误体时保留状态码说明 */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

function postJson<T = DeskResult>(path: string, body: Record<string, unknown>): Promise<T> {
  return send<T>(path, { method: 'POST', body: JSON.stringify(body) })
}

/** 用原编审号重新打开编审卷聚合视图（默认 FEAT-1740 场景）。 */
export function fetchReview(reviewNo = 'FEAT-1740'): Promise<DeskResult> {
  return send(`/api/review-desk/review/${encodeURIComponent(reviewNo)}`)
}

export function fetchScenario(): Promise<DeskResult> {
  return send('/api/review-desk/scenario')
}

/** 编审员录入意见；第一条意见会触发比例错图撤回单。 */
export function postOpinion(
  reviewNo: string,
  payload: Record<string, unknown>,
): Promise<DeskResult> {
  return postJson(`/api/review-desk/review/${encodeURIComponent(reviewNo)}/opinions`, payload)
}

/** 办理遗迹卷资料校对，返回部分校对/更正图重办清单。 */
export function runProofreading(reviewNo: string, operator: string): Promise<DeskResult> {
  return postJson(`/api/review-desk/review/${encodeURIComponent(reviewNo)}/proofreading`, {
    操作人: operator,
  })
}

/** 尺寸核对接口（比例核验 / 尺寸审定），必须关联撤回单。 */
export function runDimensionCheck(
  reviewNo: string,
  payload: { 动作: string; 图纸id?: number; 操作人?: string },
): Promise<DeskResult> {
  return postJson(`/api/review-desk/review/${encodeURIComponent(reviewNo)}/dimension-check`, payload)
}

/** 旧图纸交件号打开当时原件快照与录过的意见。 */
export function fetchHandover(handoverNo: string): Promise<DeskResult> {
  return send(`/api/review-desk/handover/${encodeURIComponent(handoverNo)}`)
}

/** 实测凭证身份认定（候选图纸可为更正版或另一遗迹重号图）。 */
export function verifyAttachment(evidenceNo: string, candidateDrawingId: number): Promise<DeskResult> {
  return postJson('/api/review-desk/identity/verify', {
    凭证编号: evidenceNo,
    候选图纸id: candidateDrawingId,
  })
}

/** 撤回单生命周期动作：核验凭证 / 办结撤回 / 驳回更正。 */
export function runWithdrawalAction(
  withdrawalNo: string,
  action: string,
  operator: string,
): Promise<DeskResult> {
  return postJson(`/api/review-desk/withdrawals/${encodeURIComponent(withdrawalNo)}/actions`, {
    action,
    操作人: operator,
  })
}
