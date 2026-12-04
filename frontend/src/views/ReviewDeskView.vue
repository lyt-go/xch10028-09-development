<template>
  <section class="page review-desk" data-testid="review-desk">
    <header class="page-head">
      <div>
        <h2>遗迹编审 · 比例错图撤回流转台</h2>
        <p class="page-desc">
          用原编审号重新打开遗迹卷：编审员录入第一条意见即送出「比例错图撤回单」，
          接上错标原图与经实测凭证认定的 1:20 更正版；随后办理资料校对与尺寸审定，
          核对哪些工作可部分校对、哪些须用更正图重办。
        </p>
      </div>
      <div class="page-actions desk-open">
        <input
          v-model="reviewNo"
          class="desk-input"
          data-testid="review-no-input"
          placeholder="原编审号，如 FEAT-1740"
          @keyup.enter="openReview"
        />
        <button class="btn primary" data-testid="review-open" type="button" @click="openReview">
          用原编审号重新打开
        </button>
      </div>
    </header>

    <p v-if="loading" class="desk-status" role="status">正在按原编审号打开编审卷…</p>
    <p v-if="pageError" class="error-text" role="alert" data-testid="page-error">{{ pageError }}</p>

    <template v-if="data">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">原编审号</span>
          <strong class="stat-value">{{ data.review.编审编号 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">编审阶段</span>
          <strong class="stat-value small">{{ data.review.编审阶段 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">撤回单</span>
          <strong class="stat-value small" :class="withdrawalClass">
            {{ data.withdrawal ? `${data.withdrawal.撤回单号} · ${data.withdrawal.状态}` : '待首条意见触发' }}
          </strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已录意见 / 可作证据</span>
          <strong class="stat-value">{{ data.opinion_count }} / {{ data.evidence_opinion_count }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">下一步比例核验用图</span>
          <strong class="stat-value small">
            {{ data.next_scale_drawing ? `${data.next_scale_drawing.绘图比例}（id=${data.next_scale_drawing.drawing_id}）` : '—' }}
          </strong>
        </article>
      </div>

      <div v-if="feedback" class="feedback" :class="feedback.kind" data-testid="feedback" role="status">
        {{ feedback.text }}
      </div>

      <!-- 撤回流转链路：编审单 → 撤回单 → 原图 + 更正版 -->
      <section class="desk-section" data-testid="chain-section">
        <h3>一、撤回流转链路：撤回单接上更正版和原图</h3>
        <div class="chain">
          <div class="chain-node node-review" data-testid="chain-review">
            <span class="node-k">遗迹编审单（原编审号）</span>
            <strong>{{ data.review.编审编号 }}</strong>
            <span class="node-meta">{{ data.review.编审人 }} · {{ data.review.编审阶段 }}</span>
            <span class="node-meta">旧交件号 {{ data.review.旧图纸交件号 }}</span>
          </div>
          <div class="chain-arrow" aria-hidden="true">→</div>
          <div
            class="chain-node node-order"
            :class="{ 'is-empty': !data.withdrawal }"
            data-testid="chain-withdrawal"
          >
            <span class="node-k">比例错图撤回单</span>
            <strong>{{ data.withdrawal ? data.withdrawal.撤回单号 : '尚未建单' }}</strong>
            <span class="node-meta">
              {{ data.withdrawal ? `状态：${data.withdrawal.状态}｜触发意见 ${data.withdrawal.触发意见编号}` : '录入第一条意见时自动生成' }}
            </span>
            <span class="node-meta">实测凭证 {{ data.review.实测凭证编号 }}</span>
          </div>
          <div class="chain-arrow" aria-hidden="true">→</div>
          <div class="chain-pair">
            <div class="drawing-card card-original" data-testid="chain-original">
              <div class="card-title">原图（错标，封存）</div>
              <div class="card-code">{{ data.original_drawing.绘图编号 }} · {{ data.original_drawing.绘图类型 }}</div>
              <div class="card-scale bad">图签比例 {{ data.original_drawing.绘图比例 }}（错标）</div>
              <div class="card-meta">交件号 {{ data.original_drawing.图纸交件号 }}</div>
              <div class="card-meta">绘图人 {{ data.original_drawing.绘图人 }} · {{ data.original_drawing.绘图日期 }}</div>
              <div class="card-flag">不得再支持新的尺寸审定；仍可打开原件与当时意见</div>
            </div>
            <div class="drawing-card card-corrected" data-testid="chain-corrected">
              <div class="card-title">更正版（实测认定）</div>
              <div class="card-code">{{ data.corrected_drawing.绘图编号 }} · {{ data.corrected_drawing.绘图类型 }}</div>
              <div class="card-scale good">{{ data.corrected_drawing.绘图比例 }}（更正版）</div>
              <div class="card-meta">交件号 {{ data.corrected_drawing.图纸交件号 }}</div>
              <div class="card-meta">勘误依据 {{ data.corrected_drawing.勘误依据?.凭证编号 }}</div>
              <div class="card-flag">比例核验与尺寸审定的唯一用图；勘误依据单独留存</div>
            </div>
          </div>
        </div>
        <div class="decoy-warning" data-testid="decoy-warning">
          ⚠ 重号陷阱：另一遗迹 <b>{{ data.decoy_drawing.绘图对象 }}</b> 也有同编号同类图
          <b>{{ data.decoy_drawing.绘图编号 }}（{{ data.decoy_drawing.绘图类型 }}，{{ data.decoy_drawing.绘图比例 }}，
          交件号 {{ data.decoy_drawing.图纸交件号 }}）</b>，尺寸链 6.00m×4.80m 与自有凭证
          PZ-1741-02 闭合。实测凭证 PZ-1740-01 认定更正版只属于 FEAT-1740 本图，<b>不得替换该图</b>。
        </div>
        <div v-if="data.identity" class="identity-box" data-testid="identity-summary">
          <div class="identity-head">
            <span class="tag" :class="data.identity.verified ? 'tag-green' : 'tag-red'">
              {{ data.identity.verified ? '身份认定通过' : '身份认定不通过' }}
            </span>
            <span>{{ data.identity.凭证编号 }}：{{ data.identity.reason || data.identity.凭证认定结论 }}</span>
          </div>
          <table class="data-table compact">
            <thead>
              <tr><th>候选图纸</th><th>所属遗迹</th><th>比例/版本</th><th>交件号</th><th>换算尺寸签名(米)</th><th>凭证吻合</th><th>认定</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in data.identity.同编号候选比对" :key="c.drawing_id" :data-testid="`identity-candidate-${c.drawing_id}`">
                <td>id={{ c.drawing_id }} {{ c.绘图编号 }}</td>
                <td>{{ c.绘图对象 }}</td>
                <td>{{ c.绘图比例 }} · {{ c.版本标记 }}</td>
                <td>{{ c.图纸交件号 }}</td>
                <td>{{ (c.换算尺寸签名_米 || []).join(' / ') }}</td>
                <td><span class="tag" :class="c.与凭证尺寸链吻合 ? 'tag-green' : 'tag-red'">{{ c.与凭证尺寸链吻合 ? '吻合' : '不闭合' }}</span></td>
                <td>{{ c.认定 }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="next-reason" data-testid="next-reason">🧭 {{ data.next_scale_reason }}</p>
      </section>

      <!-- 录入意见（首条触发撤回） -->
      <section class="desk-section" data-testid="opinion-section">
        <h3>二、录入编审意见 <span class="hint">第一条意见提交时自动送出错图撤回单</span></h3>
        <form class="opinion-form" @submit.prevent="submitOpinion">
          <label class="form-field">
            <span>意见类型</span>
            <select v-model="opinionForm.意见类型" data-testid="opinion-type">
              <option value="测量意见">测量意见（含图面量测）</option>
              <option value="尺寸核对">尺寸核对</option>
              <option value="资料校对">资料校对（不依赖比例）</option>
              <option value="尺寸审定">尺寸审定</option>
              <option value="文字意见">文字意见</option>
            </select>
          </label>
          <label class="form-field">
            <span>依据图纸</span>
            <select v-model.number="opinionForm.图纸id" data-testid="opinion-drawing">
              <option :value="19">原图 DRAW-1740 · 1:10 · JJ-1740-01（错标）</option>
              <option :value="21">更正版 DRAW-1740 · 1:20 · JJ-1740-01-R1</option>
            </select>
          </label>
          <label class="form-field">
            <span>录入人</span>
            <input v-model="opinionForm.录入人" data-testid="opinion-editor" />
          </label>
          <label class="form-field">
            <span>图上量取(mm，可选)</span>
            <input v-model.number="opinionForm.图上毫米" type="number" step="0.1" data-testid="opinion-paper-mm" placeholder="如 420" />
          </label>
          <label class="form-field">
            <span>现场实测(米，可选)</span>
            <input v-model.number="opinionForm.现场实测米" type="number" step="0.01" data-testid="opinion-measured-m" placeholder="如 8.40" />
          </label>
          <label class="form-field form-wide">
            <span>意见内容</span>
            <textarea v-model="opinionForm.意见内容" rows="3" required data-testid="opinion-content"
              placeholder="例如：量取图上房址开口长 420mm，按图签 1:10 折算 4.20m，与实测 8.40m 相差一倍……"></textarea>
          </label>
          <div class="form-actions">
            <button class="btn primary" data-testid="opinion-submit" type="submit" :disabled="submitting">
              {{ submitting ? '提交中…' : data.withdrawal ? '录入意见（保留原意见）' : '录入第一条意见并送错图撤回' }}
            </button>
          </div>
        </form>
      </section>

      <!-- 资料校对 + 尺寸审定办理 -->
      <section class="desk-section" data-testid="stage-section">
        <h3>三、办理该遗迹卷的资料校对和尺寸审定</h3>
        <div class="action-bar">
          <button class="btn primary" data-testid="proofread-run" type="button" @click="runProofreading">办理资料校对</button>
          <button class="btn" data-testid="dim-check-original" type="button" @click="checkOriginal">
            尺寸核对：原图 1:10（应被规则拦截）
          </button>
          <button class="btn" data-testid="dim-check-corrected" type="button" @click="checkCorrected">
            比例核验：更正版 1:20
          </button>
          <button class="btn" data-testid="dim-review-corrected" type="button" @click="reviewDimension">
            更正版尺寸审定（另出新意见）
          </button>
          <button class="btn" data-testid="withdrawal-verify" type="button" @click="withdrawalAction('核验凭证')">
            重新核验凭证
          </button>
          <button class="btn primary" data-testid="withdrawal-complete" type="button" @click="withdrawalAction('办结撤回')">
            办结撤回
          </button>
        </div>

        <div v-if="stageResult" class="stage-result" data-testid="stage-result">
          <template v-if="stageResult.ok === false">
            <p class="error-text">⛔ {{ stageResult.message }}</p>
            <p v-if="stageResult.next_drawing_id" class="hint-text">
              系统指引下一步用图：更正版 id={{ stageResult.next_drawing_id }}
            </p>
          </template>
          <template v-else>
            <h4>{{ stageResult.动作 || '比例核验' }}结果
              <span class="tag tag-green" v-if="stageResult.尺寸链闭合">尺寸链闭合</span>
              <span class="tag tag-red" v-else>存在偏差</span>
            </h4>
            <p class="stage-conclusion">{{ stageResult.比例核验结论 }}</p>
            <table v-if="stageResult.checks?.length" class="data-table compact" data-testid="checks-table">
              <thead>
                <tr><th>部位</th><th>图上毫米</th><th>标注比例</th><th>换算米</th><th>实测米</th><th>偏差米</th><th>吻合</th></tr>
              </thead>
              <tbody>
                <tr v-for="c in stageResult.checks" :key="c.部位" :data-testid="`check-${c.部位}`">
                  <td>{{ c.部位 }}</td><td>{{ c.图上毫米 }}</td><td>{{ c.标注比例 }}</td>
                  <td>{{ c.换算米 }}</td><td>{{ c.实测米 ?? '—' }}</td><td>{{ c.偏差米 ?? '—' }}</td>
                  <td><span class="tag" :class="c.吻合 ? 'tag-green' : 'tag-red'">{{ c.吻合 ? '吻合' : '不符' }}</span></td>
                </tr>
              </tbody>
            </table>
            <p v-if="stageResult.审定意见编号" class="hint-text">
              已生成新审定意见 {{ stageResult.审定意见编号 }}；既有测量意见原样保留，未静默替换。
            </p>
          </template>
        </div>

        <div v-if="proofPlan" class="plan-grid" data-testid="proof-plan">
          <div class="plan-col plan-partial">
            <h4>✅ 还能做的部分校对（{{ proofPlan.可部分校对.length }} 项）</h4>
            <ul>
              <li v-for="item in proofPlan.可部分校对" :key="item.item">
                <b>{{ item.item }}</b><br />
                <span class="hint-text">{{ item.依据 }}</span>
              </li>
            </ul>
          </div>
          <div class="plan-col plan-redo">
            <h4>🔁 要用更正图重办的工作（{{ proofPlan.须用更正图重办.length }} 项）</h4>
            <ul>
              <li v-for="item in proofPlan.须用更正图重办" :key="item.item">
                <b>{{ item.item }}</b><br />
                <span class="hint-text">原因：{{ item.原因 }}</span><br />
                <span class="hint-text">改用：{{ item.改用 }}</span>
              </li>
            </ul>
          </div>
        </div>
      </section>

      <!-- 意见证据视图 -->
      <section class="desk-section" data-testid="opinions-section">
        <h3>四、哪些意见还可作为校对证据</h3>
        <div class="table-scroll">
          <table class="data-table" data-testid="opinion-table">
            <thead>
              <tr><th>意见编号</th><th>类型</th><th>意见内容（原样留存）</th><th>依据图纸/交件号/比例</th><th>证据效力</th><th>处置建议</th></tr>
            </thead>
            <tbody>
              <tr
                v-for="item in data.opinions"
                :key="item.opinion.意见编号"
                :data-testid="`opinion-row-${item.opinion.意见编号}`"
              >
                <td>{{ item.opinion.意见编号 }}</td>
                <td>{{ item.opinion.意见类型 }}</td>
                <td class="content-cell">{{ item.opinion.意见内容 }}</td>
                <td class="nowrap">
                  {{ item.assessment.依据图纸.交件号 }}<br />
                  {{ item.assessment.依据图纸.比例 }} · {{ item.assessment.依据图纸.版本 }}
                </td>
                <td><span class="tag" :class="evidenceTagClass(item.assessment)">{{ item.assessment.证据效力 }}</span></td>
                <td class="content-cell">{{ item.assessment.处置建议 }}</td>
              </tr>
              <tr v-if="!data.opinions.length">
                <td colspan="6" class="empty-state">尚无意见——录入第一条意见即触发撤回流转</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 旧交件号回溯 -->
      <section class="desk-section" data-testid="handover-section">
        <h3>五、旧的图纸交件号回溯当时原件与意见</h3>
        <div class="action-bar">
          <input v-model="handoverNo" class="desk-input" data-testid="handover-input" placeholder="图纸交件号" />
          <button class="btn primary" data-testid="handover-query" type="button" @click="openHandover">打开交件号</button>
          <button class="btn ghost" type="button" @click="loadHandover('JJ-1740-01')">JJ-1740-01 原图</button>
          <button class="btn ghost" type="button" @click="loadHandover('JJ-1740-01-R1')">JJ-1740-01-R1 更正版</button>
          <button class="btn ghost" type="button" @click="loadHandover('JJ-1741-02')">JJ-1741-02 另一遗迹图</button>
        </div>
        <div v-if="handover" class="handover-box" data-testid="handover-result">
          <p class="handover-note">{{ handover.note }}</p>
          <div class="handover-snapshot">
            <h4>当时原件快照：{{ handover.original_snapshot?.绘图编号 }}
              <span class="tag" :class="handover.original_snapshot?.绘图比例 === '1:10' ? 'tag-red' : 'tag-green'">
                {{ handover.original_snapshot?.绘图比例 }}
              </span>
              <span class="tag tag-gray">{{ handover.original_snapshot?.版本标记 }}</span>
            </h4>
            <dl class="meta-dl">
              <dt>交件号</dt><dd>{{ handover.图纸交件号 }}</dd>
              <dt>绘图对象</dt><dd>{{ handover.original_snapshot?.绘图对象 }}（{{ handover.original_snapshot?.绘图类型 }}）</dd>
              <dt>绘图人/日期</dt><dd>{{ handover.original_snapshot?.绘图人 }} · {{ handover.original_snapshot?.绘图日期 }}</dd>
              <dt>关联撤回单</dt><dd>{{ handover.withdrawal_no || '—' }}（{{ handover.withdrawal_status || '无' }}）</dd>
              <dt>勘误依据</dt><dd>{{ handover.勘误依据?.凭证编号 ?? '原图交件档案本身' }}</dd>
            </dl>
          </div>
          <h4>该交件号下录过的意见（{{ handover.opinion_count }}）</h4>
          <ul v-if="handover.opinions_recorded_then?.length" class="handover-opinions">
            <li v-for="item in handover.opinions_recorded_then" :key="item.opinion.意见编号">
              <b>{{ item.opinion.意见编号 }}［{{ item.opinion.意见类型 }}］</b>
              {{ item.opinion.意见内容 }}
              <span class="tag" :class="evidenceTagClass(item.assessment)">{{ item.assessment.证据效力 }}</span>
            </li>
          </ul>
          <p v-else class="empty-state">该交件号下暂无意见记录</p>
        </div>
      </section>

      <!-- 身份核验陷阱 -->
      <section class="desk-section" data-testid="identity-section">
        <h3>六、实测凭证身份认定接口（防止更正版错换另一遗迹同编号图）</h3>
        <div class="action-bar">
          <select v-model.number="identityCandidate" data-testid="identity-candidate">
            <option :value="21">候选 id=21：FEAT-1740 更正版 DRAW-1740（1:20）</option>
            <option :value="20">候选 id=20：FEAT-1741 另一遗迹同编号图 DRAW-1740</option>
          </select>
          <button class="btn primary" data-testid="identity-verify" type="button" @click="runIdentityVerify">
            用凭证 PZ-1740-01 认定候选归属
          </button>
        </div>
        <div v-if="identityResult" class="identity-result" data-testid="identity-result">
          <p>
            <span class="tag" :class="identityResult.verified ? 'tag-green' : 'tag-red'">
              {{ identityResult.verified ? 'verified：属于本图' : 'rejected：不得替换' }}
            </span>
          </p>
          <p>{{ identityResult.reason }}</p>
        </div>
      </section>

      <footer class="page-foot">
        <span>FEAT-1740 比例错图撤回流转 · 数据由 FastAPI 领域服务实时返回</span>
        <span v-if="feedback" :class="feedback.kind === 'err' ? 'error-text' : 'ok-text'">{{ feedback.text }}</span>
      </footer>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  fetchReview,
  postOpinion,
  runProofreading as apiProofreading,
  runDimensionCheck,
  fetchHandover,
  verifyAttachment,
  runWithdrawalAction,
} from '@/api/review-desk'

const reviewNo = ref('FEAT-1740')
const data = ref<any>(null)
const loading = ref(false)
const pageError = ref('')
const feedback = ref<{ kind: 'ok' | 'err'; text: string } | null>(null)
const submitting = ref(false)
const proofPlan = ref<any>(null)
const stageResult = ref<any>(null)
const handoverNo = ref('JJ-1740-01')
const handover = ref<any>(null)
const identityCandidate = ref(21)
const identityResult = ref<any>(null)

const opinionForm = ref({
  意见类型: '测量意见',
  意见内容: '',
  录入人: '编审员沈砚',
  图纸id: 19,
  图上毫米: null as number | null,
  现场实测米: null as number | null,
})

const withdrawalClass = ref('')

function showFeedback(kind: 'ok' | 'err', text: string) {
  feedback.value = { kind, text }
}

function evidenceTagClass(assessment: any): string {
  if (assessment?.可支撑尺寸审定) return 'tag-green'
  if (assessment?.可作校对证据) return 'tag-amber'
  return 'tag-gray'
}

async function reload() {
  loading.value = true
  pageError.value = ''
  try {
    const no = reviewNo.value.trim() || 'FEAT-1740'
    data.value = await fetchReview(no)
    const status = data.value?.withdrawal?.状态
    withdrawalClass.value = status === '已办结' ? 'text-green' : status ? 'text-amber' : 'text-muted'
  } catch (error) {
    pageError.value = error instanceof Error ? error.message : '编审卷读取失败'
    data.value = null
  } finally {
    loading.value = false
  }
}

async function openReview() {
  proofPlan.value = null
  stageResult.value = null
  await reload()
}

async function submitOpinion() {
  if (!opinionForm.value.意见内容.trim()) {
    showFeedback('err', '请先填写意见内容')
    return
  }
  submitting.value = true
  feedback.value = null
  try {
    const payload: Record<string, unknown> = {
      意见类型: opinionForm.value.意见类型,
      意见内容: opinionForm.value.意见内容.trim(),
      录入人: opinionForm.value.录入人,
      图纸id: opinionForm.value.图纸id,
    }
    if (opinionForm.value.图上毫米 != null && opinionForm.value.图上毫米 !== ('' as unknown)) {
      payload.图上毫米 = Number(opinionForm.value.图上毫米)
    }
    if (opinionForm.value.现场实测米 != null) {
      payload.现场实测米 = Number(opinionForm.value.现场实测米)
    }
    const result = await postOpinion(reviewNo.value.trim() || 'FEAT-1740', payload)
    if (!result.ok) {
      showFeedback('err', result.message || '意见提交失败')
      return
    }
    showFeedback('ok', result.message)
    opinionForm.value.意见内容 = ''
    await reload()
  } catch (error) {
    showFeedback('err', error instanceof Error ? error.message : '意见提交失败')
  } finally {
    submitting.value = false
  }
}

async function runProofreading() {
  feedback.value = null
  try {
    const result = await apiProofreading(
      reviewNo.value.trim() || 'FEAT-1740',
      opinionForm.value.录入人 || '编审员沈砚',
    )
    if (!result.ok) {
      showFeedback('err', result.message || '资料校对办理失败')
      return
    }
    proofPlan.value = result
    showFeedback('ok', result.结论)
    await reload()
  } catch (error) {
    showFeedback('err', error instanceof Error ? error.message : '资料校对办理失败')
  }
}

async function runDimension(动作: string, 图纸id?: number) {
  stageResult.value = null
  feedback.value = null
  try {
    const result = await runDimensionCheck(reviewNo.value.trim() || 'FEAT-1740', {
      动作,
      图纸id,
      操作人: opinionForm.value.录入人 || '编审员沈砚',
    })
    stageResult.value = result
    if (result.ok === false) {
      showFeedback('err', result.message)
      return
    }
    showFeedback('ok', result.比例核验结论 || `${动作}已完成`)
    await reload()
  } catch (error) {
    showFeedback('err', error instanceof Error ? error.message : '尺寸核对失败')
  }
}

function checkOriginal() {
  return runDimension('尺寸审定', 19)
}

function checkCorrected() {
  return runDimension('比例核验', 21)
}

function reviewDimension() {
  return runDimension('尺寸审定', 21)
}

async function withdrawalAction(action: string) {
  feedback.value = null
  const no = data.value?.withdrawal_no || 'CW-1740'
  try {
    const result = await runWithdrawalAction(no, action, opinionForm.value.录入人 || '编审员沈砚')
    if (!result.ok) {
      showFeedback('err', result.message || `撤回单动作「${action}」失败`)
      return
    }
    showFeedback('ok', result.message)
    await reload()
  } catch (error) {
    showFeedback('err', error instanceof Error ? error.message : '撤回单动作失败')
  }
}

async function openHandover() {
  const no = handoverNo.value.trim()
  if (!no) return
  try {
    handover.value = await fetchHandover(no)
  } catch (error) {
    handover.value = null
    showFeedback('err', error instanceof Error ? error.message : '交件号打开失败')
  }
}

function loadHandover(no: string) {
  handoverNo.value = no
  void openHandover()
}

async function runIdentityVerify() {
  identityResult.value = null
  try {
    identityResult.value = await verifyAttachment('PZ-1740-01', identityCandidate.value)
  } catch (error) {
    showFeedback('err', error instanceof Error ? error.message : '身份核验失败')
  }
}

onMounted(() => {
  void reload()
})
</script>

<style scoped>
.review-desk { padding-bottom: 24px; }
.desk-open { display: flex; gap: 8px; align-items: center; }
.desk-input { border: 1px solid var(--border, #d0d5dd); border-radius: 6px; padding: 7px 10px; font-size: 13px; min-width: 200px; }
.desk-status { color: var(--muted, #667085); font-size: 13px; }
.stat-value.small { font-size: 15px; line-height: 1.4; }
.text-green { color: #15803d; }
.text-amber { color: #b45309; }
.text-muted { color: #667085; }
.ok-text { color: #15803d; }

.feedback { margin: 10px 0; padding: 10px 14px; border-radius: 8px; font-size: 13px; border: 1px solid; }
.feedback.ok { background: #ecfdf3; border-color: #abefc6; color: #067647; }
.feedback.err { background: #fef3f2; border-color: #fecdca; color: #b42318; }

.desk-section { background: #fff; border: 1px solid var(--border, #e4e7ec); border-radius: 10px; padding: 16px; margin: 14px 0; }
.desk-section h3 { margin: 0 0 12px; font-size: 15px; color: #1d2939; }
.hint { font-size: 12px; color: #98a2b3; font-weight: 400; margin-left: 8px; }
.hint-text { font-size: 12px; color: #667085; }

/* chain */
.chain { display: flex; align-items: stretch; gap: 10px; flex-wrap: wrap; }
.chain-node { flex: 1; min-width: 200px; border-radius: 8px; padding: 12px 14px; display: flex; flex-direction: column; gap: 4px; font-size: 13px; border: 1px solid; }
.node-review { background: #eff8ff; border-color: #b2ddff; }
.node-order { background: #fffaeb; border-color: #fedf89; }
.node-order.is-empty { background: #f9fafb; border-color: #e4e7ec; color: #98a2b3; }
.node-k { font-size: 11px; color: #667085; letter-spacing: 0.5px; }
.chain-node strong { font-size: 16px; color: #1d2939; }
.node-meta { font-size: 12px; color: #475467; }
.chain-arrow { align-self: center; font-size: 22px; color: #98a2b3; font-weight: 700; }
.chain-pair { display: flex; gap: 10px; flex: 2; min-width: 320px; }
.drawing-card { flex: 1; border-radius: 8px; padding: 12px; border: 1px solid; display: flex; flex-direction: column; gap: 5px; font-size: 12px; }
.card-original { background: #fef3f2; border-color: #fecdca; }
.card-corrected { background: #ecfdf3; border-color: #abefc6; }
.card-title { font-weight: 700; font-size: 13px; color: #1d2939; }
.card-code { font-weight: 600; }
.card-scale { font-weight: 700; font-size: 14px; }
.card-scale.bad { color: #b42318; }
.card-scale.good { color: #067647; }
.card-meta { color: #475467; }
.card-flag { margin-top: 4px; padding-top: 6px; border-top: 1px dashed currentColor; font-size: 11px; opacity: 0.85; }
.card-original .card-flag { color: #b42318; }
.card-corrected .card-flag { color: #067647; }

.decoy-warning { margin-top: 12px; padding: 10px 14px; background: #fff4ed; border: 1px solid #fed7aa; border-radius: 8px; font-size: 12.5px; color: #9a3412; line-height: 1.7; }
.identity-box { margin-top: 12px; }
.identity-head { display: flex; gap: 10px; align-items: flex-start; font-size: 12.5px; color: #475467; margin-bottom: 8px; line-height: 1.6; }
.next-reason { margin: 10px 0 0; font-size: 12.5px; color: #175cd3; background: #eff8ff; border-radius: 6px; padding: 8px 12px; }

/* tags */
.tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; line-height: 1.6; white-space: nowrap; border: 1px solid transparent; }
.tag-green { background: #ecfdf3; color: #067647; border-color: #abefc6; }
.tag-amber { background: #fffaeb; color: #b54708; border-color: #fedf89; }
.tag-red { background: #fef3f2; color: #b42318; border-color: #fecdca; }
.tag-gray { background: #f2f4f7; color: #475467; border-color: #e4e7ec; }

.compact th, .compact td { padding: 6px 8px; font-size: 12px; }
.nowrap { white-space: nowrap; }
.content-cell { min-width: 220px; line-height: 1.6; }

/* form */
.opinion-form { display: grid; grid-template-columns: repeat(4, minmax(140px, 1fr)); gap: 12px; }
.form-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #667085; }
.form-field input, .form-field select, .action-bar select { border: 1px solid var(--border, #d0d5dd); border-radius: 6px; padding: 7px 10px; font-size: 13px; background: #fff; }
.form-wide { grid-column: 1 / -1; }
.form-wide textarea { border: 1px solid var(--border, #d0d5dd); border-radius: 6px; padding: 8px 10px; font-size: 13px; font-family: inherit; resize: vertical; }
.form-actions { grid-column: 1 / -1; }

.action-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.action-bar .desk-input { min-width: 180px; }

.stage-result { border: 1px solid #e4e7ec; border-radius: 8px; padding: 12px 14px; background: #f9fafb; margin-top: 6px; }
.stage-result h4 { margin: 0 0 8px; font-size: 14px; display: flex; gap: 8px; align-items: center; }
.stage-conclusion { font-size: 13px; color: #1d2939; margin: 6px 0 10px; }

.plan-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 14px; }
.plan-col { border-radius: 8px; padding: 12px 14px; font-size: 12.5px; }
.plan-col h4 { margin: 0 0 8px; font-size: 13.5px; }
.plan-col ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 8px; line-height: 1.6; }
.plan-partial { background: #ecfdf3; border: 1px solid #abefc6; }
.plan-partial h4 { color: #067647; }
.plan-redo { background: #fffaeb; border: 1px solid #fedf89; }
.plan-redo h4 { color: #b54708; }

.handover-box { border: 1px solid #e4e7ec; border-radius: 8px; padding: 14px; background: #f9fafb; }
.handover-note { font-size: 12.5px; color: #175cd3; background: #eff8ff; border-radius: 6px; padding: 8px 12px; margin: 0 0 12px; }
.handover-snapshot { background: #fff; border: 1px solid #e4e7ec; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px; }
.handover-snapshot h4 { margin: 0 0 8px; font-size: 14px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.meta-dl { display: grid; grid-template-columns: 110px 1fr; gap: 4px 10px; margin: 0; font-size: 12.5px; }
.meta-dl dt { color: #667085; }
.meta-dl dd { margin: 0; color: #1d2939; }
.handover-opinions { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 8px; font-size: 12.5px; line-height: 1.7; }
.handover-opinions .tag { margin-left: 6px; }
.identity-result { border-radius: 8px; padding: 10px 14px; background: #f9fafb; border: 1px solid #e4e7ec; font-size: 13px; line-height: 1.7; }

@media (max-width: 1100px) {
  .opinion-form { grid-template-columns: repeat(2, 1fr); }
  .plan-grid { grid-template-columns: 1fr; }
  .chain-pair { flex-basis: 100%; }
}
</style>
